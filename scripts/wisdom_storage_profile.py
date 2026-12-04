"""Profile synthetic local metadata persistence and bounded queue processing."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import sqlite3
import statistics
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from designagent.wisdom.engine import Engine, Evidence
from designagent.wisdom.jobs import JobQueue, Update


def record(index):
    return Evidence(
        source_id=f"synthetic:storage-profile:{index}",
        title=f"Synthetic archive metadata record {index}",
        text=(
            f"Benign software fixture archivekey{index} category{index % 10}. "
            "This generated metadata is a persistence performance probe, "
            "not a scientific observation or a biological procedure. "
        )
        * 3,
        kind="synthetic",
        campaign_id="storage-profile",
        context={"simulated": True, "generator": "wisdom_storage_profile.py", "index": index},
        entities=(f"archivekey{index}", f"category{index % 10}"),
    )


def milliseconds(samples):
    ordered = sorted(samples)
    return {
        "samples": len(samples),
        "median_ms": statistics.median(samples) * 1000,
        "p95_ms": ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))] * 1000,
        "max_ms": max(samples) * 1000,
    }


def storage(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        groups = {}
        try:
            for name, size in db.execute("SELECT name,sum(pgsize) FROM dbstat GROUP BY name"):
                category = (
                    "fts"
                    if name.startswith("passages_")
                    else "jobs_audit"
                    if "wisdom_job" in name
                    else "evidence_events_other"
                )
                groups[category] = groups.get(category, 0) + size
        except sqlite3.OperationalError:
            groups = {"unavailable": "SQLite dbstat extension not present"}
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
    return {
        "database_bytes": path.stat().st_size,
        "pages": pages,
        "page_size": page_size,
        "page_bytes_by_group": groups,
        "wal_bytes_after_checkpoint": Path(str(path) + "-wal").stat().st_size
        if Path(str(path) + "-wal").exists()
        else 0,
    }


def inspect(path, count):
    with Engine(path, "profile-owner") as engine:
        status = engine.get_status()
        assert status["evidence"] == status["events"] == count
        assert engine.maintenance() == {"sqlite_integrity": True, "missing_index_rows": 0}
        latency = []
        for index in range(50):
            key = (index * 97) % count
            started = perf_counter()
            rows = engine.query(f"archivekey{key}", top_k=5)
            latency.append(perf_counter() - started)
            assert len(rows) == 1 and rows[0]["source_id"].endswith(f":{key}")
        common = []
        for _ in range(50):
            started = perf_counter()
            assert len(engine.query("archive metadata", top_k=5)) == min(5, count)
            common.append(perf_counter() - started)
    with Engine(path, "another-owner") as foreign:
        assert foreign.query("archive metadata") == []
        assert foreign.get_status()["evidence"] == 0
    return {
        "counts": status,
        "exact_token_fts": milliseconds(latency),
        "common_terms_fts": milliseconds(common),
        "storage": storage(path),
    }


def profile(root, count):
    direct = root / f"direct-{count}.sqlite3"
    started = perf_counter()
    with Engine(direct, "profile-owner") as engine:
        for index in range(count):
            engine.ingest_evidence(record(index))
    direct_seconds = perf_counter() - started
    direct_result = inspect(direct, count)
    queued = root / f"queue-{count}.sqlite3"
    enqueue_seconds, work_seconds, processed = 0.0, 0.0, 0
    with JobQueue(queued, "profile-owner") as queue:
        for first in range(0, count, 100):
            batch = range(first, min(first + 100, count))
            started = perf_counter()
            for index in batch:
                queue.enqueue(Update(event_id=f"queue:{index}", evidence=record(index)))
            enqueue_seconds += perf_counter() - started
            started = perf_counter()
            results = queue.run(max_jobs=100, max_seconds=300)
            work_seconds += perf_counter() - started
            assert len(results) == len(batch) and all(r["state"] == "succeeded" for r in results)
            processed += len(results)
        assert queue.status()["counts"] == {"succeeded": count}
        before = queue.status()
        assert queue.enqueue(Update(event_id="queue:0", evidence=record(0)))["state"] == "succeeded"
        assert queue.status() == before
    assert processed == count
    queued_result = inspect(queued, count)
    return {
        "records": count,
        "fixture_text_bytes": len(record(0).text.encode()),
        "direct": {
            "ingest_seconds": direct_seconds,
            "records_per_second": count / direct_seconds,
            **direct_result,
        },
        "queue": {
            "enqueue_seconds": enqueue_seconds,
            "worker_seconds": work_seconds,
            "combined_records_per_second": count / (enqueue_seconds + work_seconds),
            "batch_size": 100,
            "processed": processed,
            **queued_result,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sizes", type=int, nargs="+", default=[100, 1000, 5000])
    args = parser.parse_args()
    if any(not 1 <= size <= 10_000 for size in args.sizes):
        parser.error("sizes must be between 1 and 10000")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wisdom-profile-") as directory:
        root = Path(directory)
        result = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "environment": {
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "platform": platform.platform(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "logical_cpus": os.cpu_count(),
                "scratch_disk_free_bytes": shutil.disk_usage(root).free,
                "scratch_filesystem": str(root.anchor),
            },
            "method": "Fresh DB per size and path; one local serial writer; generated benign "
            "synthetic records; no network or embeddings; 50 warm query samples each; "
            "full per-record transactions, checkpoint before file size; queue batches100.",
            "limits": "One run per size, warm filesystem/cache, shared workstation load; "
            "not concurrency, scientific retrieval, memory, cold-start, durability-under-"
            "power-loss, or production capacity validation. Batch deadline is cooperative.",
            "source_sha256": {
                name: hashlib.sha256(Path(name).read_bytes()).hexdigest()
                for name in (
                    "scripts/wisdom_storage_profile.py",
                    "backend/designagent/wisdom/engine.py",
                    "backend/designagent/wisdom/jobs.py",
                )
            },
            "complete": False,
            "measurements": [],
        }
        for size in args.sizes:
            result["measurements"].append(profile(root, size))
            args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            print(f"completed {size} records", flush=True)
        result["complete"] = True
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
