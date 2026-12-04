"""Evaluate the locked Phase II retrieval design; no generation or biological decisions."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import statistics
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import numpy as np
from designagent.wisdom import Engine, Evidence
from designagent.wisdom.retrieval import (
    MODES,
    MiniLMEncoder,
    Retriever,
    SnapshotEncoder,
    model_manifest,
    sha256,
)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def metrics(returned, relevant, cutoff):
    returned = returned[:cutoff]
    relevant = set(relevant)
    ranks = [index + 1 for index, source in enumerate(returned) if source in relevant]
    hits = len(set(returned).intersection(relevant))
    return {
        "recall": hits / len(relevant) if relevant else None,
        "precision": hits / cutoff if relevant else None,
        "reciprocal_rank": 1 / min(ranks) if ranks else 0,
        "hit": bool(ranks),
        "abstained": not returned,
    }


def aggregate(queries, split):
    selected = [row for row in queries if row["split"] == split]
    answerable = [row for row in selected if row["relevant"]]
    negatives = [row for row in selected if not row["relevant"]]
    return {
        "questions": len(selected),
        "answerable": len(answerable),
        "negatives": len(negatives),
        "at_cutoff": {
            str(cutoff): {
                key: statistics.mean(row["metrics"][str(cutoff)][key] for row in answerable)
                if answerable
                else None
                for key in ("recall", "precision", "reciprocal_rank", "hit")
            }
            for cutoff in (1, 3, 5)
        },
        "negative_abstention_accuracy": statistics.mean(row["abstained"] for row in negatives)
        if negatives
        else None,
        "citation_resolution": (
            sum(row["valid_citations"] for row in selected)
            / sum(len(row["returned"]) for row in selected)
            if any(row["returned"] for row in selected)
            else None
        ),
        "private_leaks": sum(row["private_leaks"] for row in selected),
        "mean_query_latency_ms": statistics.mean(row["latency_ms"] for row in selected)
        if selected
        else None,
    }


def paired_interval(baseline, comparison):
    baseline = {row["id"]: row for row in baseline if row["split"] == "test" and row["relevant"]}
    differences = np.asarray(
        [
            row["metrics"]["3"]["recall"] - baseline[row["id"]]["metrics"]["3"]["recall"]
            for row in comparison
            if row["id"] in baseline
        ]
    )
    if not len(differences):
        return None
    rng = np.random.default_rng(1729)
    samples = rng.choice(differences, size=(5000, len(differences)), replace=True).mean(axis=1)
    return {
        "test_answerable_n": len(differences),
        "mean_recall_at_3_difference": float(differences.mean()),
        "paired_percentile_95_interval": np.quantile(samples, [0.025, 0.975]).tolist(),
        "wins": int((differences > 0).sum()),
        "ties": int((differences == 0).sum()),
        "losses": int((differences < 0).sum()),
        "bootstrap_seed": 1729,
        "bootstrap_samples": 5000,
        "interpretation": (
            "Descriptive paired query bootstrap; related documents and developer labels "
            "limit population inference."
        ),
    }


def plot_report(report, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 10, "svg.fonttype": "none"})
    fig, axes = plt.subplots(1, 2, figsize=(11.4, 4.4), constrained_layout=True)
    colors = ["#64748b", "#94a3b8", "#0284c7", "#7c3aed", "#0f766e", "#d97706"]
    names = ["BM25", "BM25 + graph", "BM25 + accession", "MiniLM dense", "RRF", "RRF + accession"]
    for split, axis in zip(("dev", "test"), axes):
        values = [
            report["methods"][mode]["summary"][split]["at_cutoff"]["3"]["recall"] for mode in MODES
        ]
        axis.bar(names, values, color=colors)
        axis.set_ylim(0, 1.09)
        axis.set_ylabel("Macro recall@3")
        n = report["methods"]["lexical"]["summary"][split]["answerable"]
        axis.set_title(f"{split.capitalize()} targets (n={n} answerable)")
        axis.tick_params(axis="x", rotation=25)
        axis.grid(axis="y", alpha=0.2)
        axis.set_axisbelow(True)
        for index, value in enumerate(values):
            axis.text(index, value + 0.025, f"{value:.3f}", ha="center", fontsize=9)
    fig.suptitle("Phase II: structural archive metadata retrieval", fontsize=14)
    svg = output / "retrieval_comparison.svg"
    fig.savefig(svg, metadata={"Date": None})
    lines = svg.read_text(encoding="utf-8").splitlines()
    svg.write_text("\n".join(line.rstrip() for line in lines) + "\n", encoding="utf-8")
    fig.savefig(output / "retrieval_comparison.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("docs/research/wisdom-phase2"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--model-dir", type=Path, default=Path(".tmp/models/all-MiniLM-L6-v2"))
    parser.add_argument("--snapshot", type=Path, help="Replay a verified public embedding snapshot")
    args = parser.parse_args()
    output = args.output or args.input
    output.mkdir(parents=True, exist_ok=True)
    corpus_path, questions_path = args.input / "corpus.json", args.input / "questions.json"
    freeze = read_json(args.input / "freeze.json")
    for name, expected in freeze["sha256"].items():
        if sha256(args.input / name) != expected:
            raise ValueError(f"frozen input integrity mismatch: {name}")
    corpus, questions = read_json(corpus_path), read_json(questions_path)
    source_ids = {row["source_id"] for row in corpus}
    if len(source_ids) != len(corpus):
        raise ValueError("corpus source IDs must be unique")
    if len({row["id"] for row in questions}) != len(questions):
        raise ValueError("question IDs must be unique")
    for question in questions:
        if question["split"] not in ("dev", "test") or not set(question["relevant"]) <= source_ids:
            raise ValueError(f"invalid question split or missing source: {question['id']}")
    graph_path = args.input / "relationships.json"
    graph = read_json(graph_path) if graph_path.exists() else []
    started = perf_counter()
    if args.snapshot:
        saved = read_json(args.snapshot / "embedding_manifest.json")
        if saved["corpus_sha256"] != sha256(corpus_path) or saved["questions_sha256"] != sha256(
            questions_path
        ):
            raise ValueError("snapshot was encoded from different corpus or questions")
        encoder = SnapshotEncoder(args.snapshot)
    else:
        encoder = MiniLMEncoder(args.model_dir)
    startup_ms = (perf_counter() - started) * 1000
    scratch = Path(".tmp")
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wisdom-phase2-eval-", dir=scratch) as directory:
        with Engine(Path(directory) / "evaluation.sqlite3", owner="phase2-public") as engine:
            records = {row["source_id"]: engine.ingest_evidence(Evidence(**row)) for row in corpus}
            raw_records = {row["source_id"]: row for row in corpus}
            for index, edge in enumerate(graph):
                source, target = edge["source_id"], edge["target_id"]
                attribution = edge["evidence_id"]
                engine.apply_update(
                    f"phase2-graph-{index}",
                    Evidence(**raw_records[source]),
                    [
                        {
                            "source_id": records[source]["evidence_id"],
                            "target_id": records[target]["evidence_id"],
                            "kind": edge["kind"],
                            "evidence_id": records[attribution]["evidence_id"],
                        }
                    ],
                )
            started = perf_counter()
            retriever = Retriever(engine, list(records.values()), encoder)
            document_encoding_ms = (perf_counter() - started) * 1000
            methods = {}
            for mode in MODES:
                rows = []
                for question in questions:
                    started = perf_counter()
                    found = retriever.query(question["query"], mode, top_k=5)
                    latency_ms = (perf_counter() - started) * 1000
                    returned = [row["source_id"] for row in found]
                    rows.append(
                        {
                            **question,
                            "returned": returned,
                            "abstained": not found,
                            "metrics": {
                                str(k): metrics(returned, question["relevant"], k)
                                for k in (1, 3, 5)
                            },
                            "valid_citations": sum(
                                engine.get_evidence(row["evidence_id"]) is not None for row in found
                            ),
                            "private_leaks": sum(row["owner"] != "phase2-public" for row in found),
                            "latency_ms": latency_ms,
                            "evidence": [
                                {
                                    key: row.get(key)
                                    for key in (
                                        "evidence_id",
                                        "source_id",
                                        "title",
                                        "section",
                                        "access",
                                        "source_url",
                                        "doi",
                                        "context",
                                        "retrieval_score",
                                        "retrieval_path",
                                    )
                                }
                                for row in found
                            ],
                        }
                    )
                methods[mode] = {
                    "summary": {split: aggregate(rows, split) for split in ("dev", "test")},
                    "queries": rows,
                }
            query_texts = [row["query"] for row in questions]
            query_vectors = encoder.encode(query_texts)
            np.savez_compressed(
                output / "embedding_snapshot.npz",
                documents=retriever.vectors,
                queries=query_vectors,
            )
            snapshot = {
                "model": model_manifest(),
                "corpus_sha256": sha256(corpus_path),
                "questions_sha256": sha256(questions_path),
                "npz_sha256": sha256(output / "embedding_snapshot.npz"),
                "document_source_ids": [
                    retriever.records[eid]["source_id"] for eid in retriever.ids
                ],
                "document_text_sha256": [
                    hashlib.sha256(text.encode()).hexdigest() for text in retriever.documents
                ],
                "query_ids": [row["id"] for row in questions],
                "query_text_sha256": [
                    hashlib.sha256(text.encode()).hexdigest() for text in query_texts
                ],
                "dtype": "float32",
                "document_shape": list(retriever.vectors.shape),
                "query_shape": list(query_vectors.shape),
                "privacy": (
                    "Public corpus only. Never reuse this public snapshot for private-owner data."
                ),
            }
    source_splits = {
        split: {source for row in questions if row["split"] == split for source in row["relevant"]}
        for split in ("dev", "test")
    }
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "freeze": freeze,
        "corpus_sha256": sha256(corpus_path),
        "questions_sha256": sha256(questions_path),
        "graph_sha256": sha256(graph_path) if graph_path.exists() else None,
        "retrieval_design_sha256": sha256(args.input / "retrieval_design.json"),
        "model": model_manifest(),
        "embedding_execution": "verified_snapshot_replay" if args.snapshot else "actual_local_onnx",
        "corpus_count": len(corpus),
        "question_count": len(questions),
        "graph_edge_count": len(graph),
        "model_startup_ms": startup_ms,
        "document_encoding_ms": document_encoding_ms,
        "methods": methods,
        "paired_test_recall_at_3_vs_lexical": {
            mode: paired_interval(methods["lexical"]["queries"], methods[mode]["queries"])
            for mode in MODES
            if mode != "lexical"
        },
        "target_source_overlap_dev_test": sorted(
            source_splits["dev"].intersection(source_splits["test"])
        ),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "packages": {
                name: importlib.metadata.version(name)
                for name in (
                    ("numpy", "matplotlib", "pydantic")
                    if args.snapshot
                    else ("numpy", "onnxruntime", "tokenizers", "matplotlib", "pydantic")
                )
            },
        },
        "limitations": [
            "Curated public metadata corpus and assistant-authored labels; expert review pending.",
            "Same indexed corpus; dev/test separate targets, not a new external corpus.",
            "Pretraining may include public facts; no fine-tuning or label-based tuning.",
            "Dense/RRF lack a calibrated threshold and return candidates for negatives.",
            "Citation resolution is record existence, not claim entailment or source truth.",
            "Graph edges are explicit references, not causal or biological discoveries.",
            "Single CPU timing includes query inference, excluding startup/document encoding.",
            "No answers, biological decisions, campaign efficacy or scientific validity measured.",
        ],
    }
    (output / "embedding_manifest.json").write_text(
        json.dumps(snapshot, indent=2), encoding="utf-8"
    )
    (output / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    plot_report(report, output)
    print(json.dumps({mode: values["summary"] for mode, values in methods.items()}, indent=2))
    print(f"Wrote measured results and public embedding snapshot to {output}")


if __name__ == "__main__":
    main()
