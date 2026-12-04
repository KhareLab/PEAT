"""Compare the existing online literature task with the frozen local evidence task."""

import argparse
import asyncio
import hashlib
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from designagent.tools.literature import literature_lookup
from designagent.wisdom.engine import Engine, Evidence

DATA = Path(__file__).resolve().parents[1] / "docs/research/wisdom-phase2"
QUERY = "MolProbity"


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    result = await literature_lookup(query=QUERY, limit=3)
    online = {
        "seconds": round(time.perf_counter() - start, 4),
        "returned": result["n_refs"],
        "refs": [
            {
                **{k: r[k] for k in ("id", "doi", "title", "year")},
                "excerpt_chars": len(r["abstract"]),
            }
            for r in result["refs"]
        ],
    }
    raw = (DATA / "corpus.json").read_bytes()
    with tempfile.TemporaryDirectory() as tmp, Engine(Path(tmp) / "local.db", "compare") as eng:
        for payload in json.loads(raw):
            eng.ingest_evidence(Evidence(**payload))
        start = time.perf_counter()
        rows = eng.query(QUERY, 3)
        offline = {
            "seconds": round(time.perf_counter() - start, 4),
            "source_ids": [r["source_id"] for r in rows],
            "corpus_sha256": hashlib.sha256(raw).hexdigest(),
        }
    report = {
        "utc": datetime.now(timezone.utc).isoformat(),
        "query": QUERY,
        "existing_peat_europe_pmc": online,
        "frozen_bm25": offline,
        "comparison": "Different source populations. Descriptive only.",
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
