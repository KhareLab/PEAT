# Validation and execution record — 2026-11-30

## Final prototype checks

| Check | Actual result |
| --- | --- |
| Focused engine, source and HTTP tests | 30 passed, 0 failed, 0 skipped, 0.95 seconds |
| Complete deterministic demo | Completed; output in `results.json` |
| Ruff on all changed Python paths | Passed |
| Ruff formatting check | 9 files already formatted |
| Existing slide anchor checker | 42/46 verified; four missing references to absent `refcodes/flowgentic/.../fault_tolerance.py` |
| Source XML network request | Timed out; explicit `retrieval_failure` manifest retained |

Final test command:

```powershell
$env:PYTHONPATH='backend'
..\PEAT-v2\.venv\Scripts\python.exe -m pytest --noconftest tests/test_wisdom_engine.py tests/test_wisdom_sources.py tests/test_wisdom_service.py --basetemp=.tmp/wisdom-final2 -q
```

The 30 tests cover 14 engine cases, 10 source-parser cases (including parameterized
identifiers/license URLs), and six HTTP cases. The selected tests exercised validation,
idempotent ingestion/events, changed-event rejection, transactional rollback, citation
resolution, exact IDs, explicit one-hop relationships, interpretation references,
cross-owner reads/writes, BM25 score/order isolation, v1-to-v2 index rebuilding,
restart persistence, conflicts, abstention, the full loop, DOI/access separation,
source licenses, malformed XML entities, HTTP credential enforcement and spoof rejection.

An independent code review found three defects in the first implementation: global
FTS statistics could influence other owners' scores; non-ASCII bearer text could
raise a comparison error; unrelated permission links could pass the license gate.
All were fixed with regression coverage. The final index partitions isolate owner
BM25 statistics as well as returned records. No benchmark questions or relevance
labels were changed to obtain the measured retrieval results.

An initial HTTP test run stalled inside the execution sandbox. The first completed
HTTP run exposed three FastAPI dependency-annotation failures; those were fixed,
and all final tests above passed using local synthetic data outside that sandbox.
The final result does not count interrupted runs or earlier failures as passes.

The anchor checker was run because repository guidance requests it after backend
edits. All existing checked source anchors resolved except four references to a
missing optional middleware source checkout. Existing cited backend files were
not edited, and no slide files or unrelated dependencies were changed to hide this
environmental limitation.

## Evaluation scope

Ten frozen questions: eight answerable and two required-abstention. Eleven total
fixture records, of which ten are visible to the benchmark owner. The owner store
contains four relationships and thirteen events after fixture loading. Final
recall@3 is 0.750 lexical and 0.875 with relationships; precision@3 is 0.333 and
0.375; MRR@3 is 0.750 and 0.8125. Both return zero private fixture records, both
abstain on the unsupported/private questions, and all returned evidence IDs resolve.
The two-query abstention check is not a broad false-answer guarantee.

The runtime, environment versions, exact query labels/outputs and observed latency
are machine-readable in `results.json`. The run uses Python 3.12.14, SQLite 3.53.1,
Pydantic 2.14.1 and Windows 11. There is no random sampling. Latency is one tiny local
run and cannot establish comparative production performance. The committed results
are an actual run, and rerunning the demo refreshes its timestamps/latency only.

Baseline A is source-inspected PEAT abstract/context behavior, not a numerically
executed comparator. Baseline B and C are the measured FTS5 and one-hop methods.
Baseline D, dense retrieval, was not implemented. RQ2 is evaluated only on constructed
mechanics; RQ3 separation, RQ4 persistence/information changes and RQ5 independent
calling receive software-level checks. RQ1 real scientific retrieval and scientific
decision benefit remain unanswered.

## Isolation and prior engineering work

The Wisdom worktree is based on freshly fetched upstream main `9deec6d` and uses
`feat/wisdom-engine-prototype`, never main. The older dirty `PEAT` checkout was not
edited. `PEAT-v2` remained on its existing HPC branch, with no source changes.
The prototype does not read or modify production lake, artifacts, credentials,
user observations or deployed services. No live HPC jobs, model calls, production
deployment, merges, force pushes or history rewrites were performed.

Separate HPC checks on fork revision `e749c84`: 194 backend regression tests, 49
frontend unit tests, TypeScript/Vite build, Ruff and diff checks passed. These are
fresh scoped checks, not the historical full-suite figures. The exact source and
commands are in `HPC_REVIEW.md`.

The connector HPC PR action initially failed with GitHub integration HTTP 403.
Existing authorized Git credentials subsequently enabled authenticated CLI creation
of [PR #17](https://github.com/KhareLab/PEAT/pull/17), assigned to `drawadiagram`;
source branch, exact SHA, target and assignee were independently read back.
Its exact submitted description is in `HPC_PR_BODY.md`.
Linode SSH stopped at strict unknown-host-key verification;
no password was supplied, no remote command ran and no host key was accepted.

## Not established

No complete upstream backend run, browser e2e, load test, paid model test, live HPC
execution, downloaded full-text article, deployed server, autonomous scheduler,
production authorization audit, expert-reviewed scientific benchmark, semantic
support evaluation, biochemical validity or publication novelty is claimed.

The remaining operational blockers are full-text endpoint timeout and a trusted
Linode host fingerprint. The prototype remains usable offline while these are unresolved.

## Publication

The Wisdom branch was pushed to `RaghulKS/KhareLab-PEAT`, and no upstream Wisdom PR
was opened. Automatic approval review initially rejected publication because exact
destination ownership/trust had not been established. The connected account and
repository metadata then confirmed the same owner ID, public fork relationship,
and push permission. Re-review approved the same explicitly authorized destination,
and Git push succeeded. The reviewed branch contains original prototype code,
synthetic fixtures/results and public-source research notes; no private email,
credentials, laboratory data, full article or production database is included.
