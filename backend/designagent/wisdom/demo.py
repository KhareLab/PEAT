"""Run the frozen synthetic retrieval benchmark and a scripted feedback loop.

Run from the repository root with PYTHONPATH=backend. No provider, HPC, or
scientific experiments are contacted; every result is a software fixture.
"""

import hashlib
import json
import platform
import sqlite3
import statistics
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import pydantic

from . import Engine, Evidence

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "docs" / "research" / "wisdom-engine"
SPEC = OUTPUT / "benchmark_spec.json"


def load_fixture(engine, db_path, spec):
    records = {}
    fixtures = {}
    for raw in spec["corpus"]:
        raw = dict(raw)
        owner = raw.pop("owner", "benchmark-owner")
        if raw["kind"] == "interpretation":
            raw["supports"] = tuple(
                records[edge["target"]]["evidence_id"]
                for edge in spec["relationships"]
                if edge["source"] == raw["source_id"] and edge["kind"] == "DERIVED_FROM"
            )
        evidence = Evidence(**raw)
        fixtures[evidence.source_id] = evidence
        if owner == "benchmark-owner":
            records[evidence.source_id] = engine.ingest_evidence(evidence)
        else:
            private = Engine(db_path, owner=owner)
            try:
                records[evidence.source_id] = private.ingest_evidence(evidence)
            finally:
                private.close()
    for index, edge in enumerate(spec["relationships"]):
        relationship = {
            "source_id": records[edge["source"]]["evidence_id"],
            "target_id": records[edge["target"]]["evidence_id"],
            "kind": edge["kind"],
            "evidence_id": records[edge["attribution"]]["evidence_id"],
        }
        engine.apply_update(f"benchmark-edge-{index}", fixtures[edge["source"]], [relationship])
    return records


def evaluate(engine, spec):
    report = {}
    for mode in spec["protocol"]["modes"]:
        results = []
        for question in spec["questions"]:
            started = perf_counter()
            rows = engine.query(question["text"], top_k=3, relationships=mode == "relationship")
            elapsed = (perf_counter() - started) * 1000
            returned = [row["source_id"] for row in rows]
            relevant = set(question["relevant"])
            hits = relevant.intersection(returned)
            ranks = [index + 1 for index, source in enumerate(returned) if source in relevant]
            citation_valid = sum(
                engine.get_evidence(row["evidence_id"]) is not None
                and bool(row.get("source_id"))
                and bool(row.get("content_hash"))
                for row in rows
            )
            results.append(
                {
                    "id": question["id"],
                    "category": question["category"],
                    "query": question["text"],
                    "answerable": question["answerable"],
                    "relevant": sorted(relevant),
                    "returned": returned,
                    "recall_at_3": len(hits) / len(relevant) if relevant else None,
                    "precision_at_3": len(hits) / 3 if relevant else None,
                    "reciprocal_rank": 1 / min(ranks) if ranks else 0,
                    "hit": bool(hits),
                    "abstained": not rows,
                    "valid_citations": citation_valid,
                    "returned_count": len(rows),
                    "private_leaks": sum(row.get("owner") != "benchmark-owner" for row in rows),
                    "latency_ms": round(elapsed, 4),
                    "expected_failure": question.get("expected_failure"),
                    "evidence": [
                        {
                            key: row.get(key)
                            for key in (
                                "evidence_id",
                                "source_id",
                                "title",
                                "kind",
                                "section",
                                "source_url",
                                "doi",
                                "access",
                                "campaign_id",
                                "artifact_ref",
                                "context",
                                "revision",
                                "retrieval_path",
                            )
                        }
                        for row in rows
                    ],
                }
            )
        answerable = [item for item in results if item["answerable"]]
        unanswerable = [item for item in results if not item["answerable"]]
        count = sum(item["returned_count"] for item in results)
        report[mode] = {
            "summary": {
                "recall_at_3": statistics.mean(item["recall_at_3"] for item in answerable),
                "precision_at_3": statistics.mean(item["precision_at_3"] for item in answerable),
                "mrr_at_3": statistics.mean(item["reciprocal_rank"] for item in answerable),
                "hit_rate": statistics.mean(item["hit"] for item in answerable),
                "citation_validity": sum(item["valid_citations"] for item in results) / count
                if count
                else None,
                "private_leakage": sum(item["private_leaks"] for item in results) / count
                if count
                else None,
                "abstention_accuracy": statistics.mean(item["abstained"] for item in unanswerable),
                "mean_latency_ms": statistics.mean(item["latency_ms"] for item in results),
                "answerable_queries": len(answerable),
                "unanswerable_queries": len(unanswerable),
            },
            "queries": results,
        }
    return report


def scripted_decision(rows):
    latest = max(rows, key=lambda row: row["revision"])
    return "advance" if latest["context"]["validation_passed"] else "pause_for_review"


def closed_loop(db_path):
    engine = Engine(db_path, owner="loop-owner")
    public = engine.ingest_evidence(
        Evidence(
            source_id="PDB:1UBQ",
            title="RCSB PDB entry 1UBQ",
            text="PDB entry 1UBQ describes ubiquitin's crystal structure refined at 1.8 angstroms.",
            kind="annotation",
            source_url="https://www.rcsb.org/structure/1UBQ",
            doi="10.2210/pdb1UBQ/pdb",
            entities=("1UBQ", "ubiquitin"),
            context={
                "origin": "Original paraphrase of inspected RCSB entry, 2026-11-30",
                "measurement_type": "published structural annotation",
                "scope": "Structure resolution is not evidence of activity or stability",
            },
        )
    )
    initial = Evidence(
        source_id="SYN-LOOP-001",
        title="Synthetic initial state",
        kind="synthetic",
        text="LOOP-DEMO initial simulated validation passes.",
        campaign_id="CAM-LOOP",
        artifact_ref="fixture://loop/initial",
        revision=1,
        context={"simulated": True, "validation_passed": True, "structure_id": "1UBQ"},
    )
    first = engine.apply_update("loop-initial", initial)
    before = scripted_decision(engine.query("LOOP-DEMO"))
    engine.close()
    engine = Engine(db_path, owner="loop-owner")
    try:
        restarted = scripted_decision(engine.query("LOOP-DEMO"))
        observation = Evidence(
            source_id="SYN-LOOP-002",
            title="Synthetic feedback observation",
            kind="synthetic",
            text="LOOP-DEMO new simulated observation fails the validation threshold.",
            campaign_id="CAM-LOOP",
            artifact_ref="fixture://loop/feedback",
            revision=2,
            context={"simulated": True, "validation_passed": False},
        )
        next_record = engine.ingest_evidence(observation)
        edges = [
            {
                "source_id": next_record["evidence_id"],
                "target_id": first["evidence_id"],
                "kind": "SUPERSEDES",
                "evidence_id": next_record["evidence_id"],
            }
        ]
        updated = engine.apply_update("loop-feedback", observation, edges)
        retry = engine.apply_update("loop-feedback", observation, edges)
        after = scripted_decision(engine.query("LOOP-DEMO"))
        assert before == restarted == "advance"
        assert after == "pause_for_review"
        assert updated["evidence_id"] == retry["evidence_id"]
        assert engine.get_evidence(first["evidence_id"]) is not None
        return {
            "simulated": True,
            "decision_policy": "Use validation_passed on highest retrieved revision",
            "before_restart": before,
            "after_restart": restarted,
            "after_feedback": after,
            "retry_is_idempotent": True,
            "history_preserved": True,
            "feedback_artifact": observation.artifact_ref,
            "public_annotation": {
                "evidence_id": public["evidence_id"],
                "source_id": public["source_id"],
                "source_url": public["source_url"],
                "text": public["text"],
                "role": "Benign public context; simulated decisions do not derive from resolution",
                "survived_restart": engine.get_evidence(public["evidence_id"]) is not None,
            },
            "limitations": (
                "Scripted in-process decisions and simulated observations; "
                "no LLM, broker, HPC, live science, or external adapter."
            ),
        }
    finally:
        engine.close()


def chart(report):
    bars = []
    labels = [
        ("recall_at_3", "Recall@3"),
        ("precision_at_3", "Precision@3"),
        ("mrr_at_3", "MRR@3"),
        ("hit_rate", "Hit rate"),
    ]
    for index, (key, label) in enumerate(labels):
        y = 65 + index * 65
        bars.append(f'<text x="20" y="{y + 13}" font-size="13">{label}</text>')
        for offset, mode, color in ((0, "lexical", "#64748b"), (22, "relationship", "#0f766e")):
            value = report[mode]["summary"][key]
            bars.append(
                f'<rect x="140" y="{y + offset}" width="{value * 300:.1f}" '
                f'height="17" fill="{color}"/>'
            )
            bars.append(
                f'<text x="{145 + value * 300:.1f}" y="{y + offset + 13}" '
                f'font-size="12">{value:.3f}</text>'
            )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="560" height="380" viewBox="0 0 560 380">'
        '<rect width="560" height="380" fill="white"/><g font-family="sans-serif" fill="#17202a">'
        '<text x="20" y="25" font-size="17">'
        "Synthetic retrieval fixture: 8 answerable queries</text>"
        '<text x="20" y="46" font-size="12">'
        "Gray: lexical | Green: one-hop relationships | top k = 3</text>"
        + "".join(bars)
        + '<text x="20" y="355" font-size="12">'
        "Constructed examples; no scientific or production-performance claim.</text></g></svg>"
    )


def main():
    started = perf_counter()
    spec_bytes = SPEC.read_bytes()
    spec = json.loads(spec_bytes.decode("utf-8-sig"))
    scratch = ROOT / ".tmp"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wisdom-demo-", dir=scratch) as directory:
        db_path = Path(directory) / "benchmark.sqlite3"
        engine = Engine(db_path, owner="benchmark-owner")
        try:
            load_fixture(engine, db_path, spec)
            retrieval = evaluate(engine, spec)
            status = engine.get_status()
            maintenance = engine.maintenance()
        finally:
            engine.close()
        result = {
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "benchmark_sha256": hashlib.sha256(spec_bytes).hexdigest(),
            "disclaimer": spec["purpose"],
            "protocol": spec["protocol"],
            "retrieval": retrieval,
            "closed_loop": closed_loop(Path(directory) / "loop.sqlite3"),
            "status": status,
            "maintenance": maintenance,
            "environment": {
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "pydantic": pydantic.__version__,
                "platform": platform.platform(),
                "randomness": "none; deterministic fixtures and tie breaks",
                "fts5": True,
                "method": "single local run, no warmup or repetitions",
            },
            "execution_seconds": round(perf_counter() - started, 6),
        }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (OUTPUT / "retrieval_comparison.svg").write_text(chart(retrieval), encoding="utf-8")
    print(json.dumps({mode: values["summary"] for mode, values in retrieval.items()}, indent=2))
    print(json.dumps(result["closed_loop"], indent=2))
    print(f"Wrote {OUTPUT / 'results.json'}")


if __name__ == "__main__":
    main()
