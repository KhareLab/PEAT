# Wisdom Engine research prototype

This experimental component stores scientific evidence independently of PEAT's chats,
accepts retry-safe updates, and returns owner-scoped passages with provenance. It has
an optional authenticated local HTTP adapter. It is not connected to the live PEAT
application, its databases, or any HPC endpoint.

## Run the complete demonstration

From this worktree in PowerShell, using the already installed adjacent environment:

```powershell
..\PEAT-v2\.venv\Scripts\python.exe scripts/wisdom_demo.py
```

On another machine, use an activated Python >=3.11 environment with PEAT's existing
Pydantic >=2 dependency: `python scripts/wisdom_demo.py`. No model key, GPU, network,
or full PEAT middleware installation is required for this isolated demonstration.
For the complete application, the supported setup remains `scripts/setup.sh`.
No new dependency was added for the prototype.

The command creates a temporary database, loads the fixed benchmark, compares both
retrieval modes, closes and reopens an independent loop database, adds simulated
feedback, and writes [results.json](results.json) and
[retrieval_comparison.svg](retrieval_comparison.svg). Temporary demo databases are
removed after execution. Persistence is tested by reopening the same on-disk file
before cleanup, rather than keeping the original Python object alive.

The actual observed loop is `advance -> restart: advance -> feedback: pause_for_review`.
Both historical observations and an attributed public [RCSB 1UBQ annotation](https://www.rcsb.org/structure/1UBQ)
survive the restart. The policy is scripted; its decisions are not scientific conclusions.

## Validation

```powershell
$env:PYTHONPATH='backend'
..\PEAT-v2\.venv\Scripts\python.exe -m pytest --noconftest tests/test_wisdom_engine.py tests/test_wisdom_sources.py tests/test_wisdom_service.py --basetemp=.tmp/wisdom-tests -q
..\PEAT-v2\.venv\Scripts\ruff.exe check backend/designagent/wisdom scripts/wisdom_demo.py tests/test_wisdom_engine.py tests/test_wisdom_sources.py tests/test_wisdom_service.py
```

`--noconftest` deliberately isolates these tests from the main suite's heavyweight
middleware fixture imports. It does not disable any test in the selected files.
The final executed check is recorded in [VALIDATION.md](VALIDATION.md).

## Contents

- [Literature review and access ledger](literature-review.md): the three recommended papers.
- [Technology decision matrix](technology-decisions.md): selected alternatives and primary sources.
- [Architecture and integration seams](ARCHITECTURE.md): current, prototype, future, lifecycle diagrams.
- [Benchmark methodology](BENCHMARK.md), [frozen specification](benchmark_spec.json),
  [machine-readable results](results.json), and [chart](retrieval_comparison.svg).
- [Validation, limitations, and execution record](VALIDATION.md).
- [Prepared Wisdom Engine discussion PR description](WISDOM_PR_DRAFT.md). No upstream PR was opened.
- [Separate HPC review](HPC_REVIEW.md) and [prepared HPC PR body](HPC_PR_BODY.md).
- [Actual full-text ingestion access result](source-ingestion.json).

Implementation: `backend/designagent/wisdom/engine.py`, `sources.py`, `service.py`,
`demo.py`; tests: `tests/test_wisdom_engine.py`, `test_wisdom_sources.py`,
`test_wisdom_service.py`; root-independent runner: `scripts/wisdom_demo.py`.

## Optional local HTTP experiment

Use an environment containing PEAT's existing FastAPI and Uvicorn dependencies.
Provision a strong random bearer credential without putting its value in source or
shell history; configure `WISDOM_API_TOKEN` (at least 24 characters), `WISDOM_OWNER`,
and `WISDOM_DB` (an isolated database path), then run:

```powershell
$env:PYTHONPATH='backend'
python -m designagent.wisdom.service
```

This binds only `127.0.0.1:8011`. Stop it with Ctrl+C when finished. No service was
left running by the research session. `create_app(path, {token: owner})` supports
several operator-provisioned identities; request bodies cannot choose owners.
Endpoints are authenticated `GET /status`, `POST /evidence`, `POST /updates`,
`GET /query?q=...&top_k=5&relationships=true`, `GET /evidence/{id}`, and
`GET /evidence/{id}/relationships`. Request evidence schemas are in the generated
OpenAPI specification. This local adapter is not a production deployment.

## Optional licensed full-text ingestion

```powershell
$env:PYTHONPATH='backend'
python -m designagent.wisdom.sources PMC8586995 --db .tmp/public-source.db --owner demo-research --manifest .tmp/source-manifest.json
```

The downloader accepts only a PMCID and a fixed Europe PMC endpoint, not arbitrary
URLs. It requires an explicit supported CC BY, CC BY-SA or CC0 license URL before
parsing body paragraphs. It preserves section, DOI availability, article identity,
license, and raw XML digest. It writes one passage per transaction; whole-document
atomicity is not claimed. No full article is committed. The actual attempted request
timed out, so real full-text network ingestion remains unverified. Original tiny XML
fixtures test the parser and restricted-content rejection offline.

Dense retrieval, automatic entity extraction, autonomous scheduling, scientific
belief revision, and a live PEAT integration remain future work.
