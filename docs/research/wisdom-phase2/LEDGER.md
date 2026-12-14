# Phase II execution ledger

Worktree `PEAT-wisdom-phase2` · branch `feat/wisdom-engine-scientific-validation` · December 4, 2026. This directory contains only research documentation, public evidence, measurements and example configuration. The acquisition caches, local databases, bearer tokens and model weights are outside the Git deliverables.

| Stage | Evidence and result |
|---|---|
| A. Baseline and design | Verified upstream and fork refs, isolated worktree from `7924568`, ran the original 30 tests and original demo. Committed protocol `49f87fe` before collecting ranking results. |
| B. Corpus | Verified six entries and two licensed articles. Corrected an acquisition rendering that described a PMID as a DOI before the freeze. Frozen inputs in `2279229`. Fresh RCSB normalization reproduced 30 annotations; cached full-text XML reproduced six passages. Final live article refetch was not repeated. Tooling and review packet in `9efb39c`. |
| C. Retrieval | All six methods used identical frozen judgments. Actual pinned model scored locally. Public snapshot replay reproduced all six ranking orders. Research artifacts in `938ecd3`. Git normally translated Windows line endings; `901c65d` preserved the original scored byte streams for all platforms. [Retrieval](RETRIEVAL.md) |
| D. Durable knowledge | Scoped queue, scheduling interface and crash-window tests in `7560853`. A loopback service accepted a synthetic observation, exited, and a worker wrote the receipt. A fresh process served it. The five decision cases and five source-field checks passed. A changed digest here is deliberately simulated, without claiming that the provider revised the source. |
| E. PEAT and safety | Signed-in chat and source answers in `4f96631`. Verified user/session isolation, immediate-support challenge handling and rejection of an unrelated SQLite database. A Windows credential-scan test needed to release Kuzu's file handle to read its bytes; the test still scans the graph file. Human review remains pending. |
| F. Research and handoff | Frozen inputs, per-query outputs, figures, visual catalogue, measured local performance, expert packet, report, draft PR accompany the branch. Full default Linux test receipt below. |

## Reproduce on this Windows workstation

Set the working directory to the root of this worktree. The sibling application's existing Python environment includes the regular PEAT dependencies. The research environment is prepared independently as documented in [Retrieval](RETRIEVAL.md). A standalone clone should use the project's regular installation procedure or an equivalent prepared development environment.

```powershell
$env:PYTHONPATH='backend;.'
$python='..\PEAT-v2\.venv\Scripts\python.exe'
& $python scripts/wisdom_acquire.py
& $python scripts/wisdom_phase2_demo.py --out .tmp/reproduce
& $python -m pytest -q tests/test_auth.py -k wisdom_commands
.venv-phase2\Scripts\python.exe -m pytest --noconftest -q tests/test_wisdom_retrieval.py
.venv-phase2\Scripts\python.exe scripts/wisdom_phase2_evaluate.py --snapshot docs/research/wisdom-phase2 --output .tmp/replay
.venv-phase2\Scripts\python.exe scripts/wisdom_phase2_evaluate.py --model-dir .tmp/models/all-MiniLM-L6-v2 --output .tmp/onnx
```

For a live reproduction of the existing PEAT search task use `python scripts/wisdom_compare_literature.py --output .tmp/online-comparison.json`. Results and latency can vary with the provider. For the local SQLite storage experiment use `python scripts/wisdom_storage_profile.py --output .tmp/storage-profile.json`. Temporary disk use and worker time increase with the generated record count.

## Validation and outstanding checks

- Linux default suite, from the worktree: `wsl -d Ubuntu -- env PYTHONPATH=backend:. ../PEAT-v2/.venv-linux/bin/python -m pytest -q --tb=short`. **476 passed, 4 skipped, 12 deselected, 80.37 s**. Live, remote and paid-LLM tiers are opt-in. The isolated Windows research environment exercised actual ONNX inference separately.
- Acquisition tests: **9 passed**. Retrieval tests: **10 passed** in the optional environment. The neural environment issued an unrecognized asyncio configuration warning because the small research environment omits pytest-asyncio. These figures are suite-specific and overlap the Linux total.
- Native Windows full-suite diagnostics initially reported **14 failures, 463 passes, 3 skips, 12 deselections**. Twelve failures involved pre-existing OS-specific shell/argv, Globus/path or text encoding behavior. Two came from importing optional neural/plotting dependencies in the base environment. The plotting import now occurs on the plot path and the real-model test detects its runtime. Use the full Linux result above and the independent neural tests for release evidence.
- The viewer was exercised in a clean headless Chromium instance: 40 records, an empty search result, navigation from a claim to a previously filtered record, and the original HTTPS source link. The PEAT chat test uses the real FastAPI and graph via TestClient. Browser chat, deployed remote callers, live HPC, wet-lab validation, model fine-tuning and expert adjudication were outside this run.
- Full Git diff and tracked-file inventory were reviewed. Use `git log --oneline 7924568..HEAD` for subsequent commits and `git status --short --branch` to inspect local changes. Repeat the two separate reference checks below before future publication claims.
- A clean Git archive reproduced the frozen corpus, process-restart demo and all 216 query-by-method ranking and metric records. All new local documentation links resolved. Ruff passed for every changed Python file and the Git whitespace check passed. A credential-pattern scan of changed files found only unchanged markers in a pre-existing authentication test. Added lines had zero matches.

```powershell
git rev-parse HEAD
git ls-remote https://github.com/RaghulKS/KhareLab-PEAT.git refs/heads/feat/wisdom-engine-scientific-validation
```

## Next experiment

Obtain permission for one read-only, historical lab record and agree with Mason on a concrete information decision, a no-memory baseline and the evidence required to abstain. Preserve v1. Collect independent judgments from qualified reviewers, group new test queries by held-out source family, record disagreements, and freeze new inputs before scoring. Record the authorized identity model and retention policy before introducing any real campaign data.
