# Previous HPC integration review — 2026-11-30

## Outcome

The revised HPC branch is suitable for maintainer review based on the focused code inspection and fresh offline checks below. PR creation was attempted under the mission's authorization, but the connected GitHub integration rejected the create request with HTTP 403, `Resource not accessible by integration`. No pull request was created, no assignment was made, and nothing was merged or deployed.

Exact prepared title: **Fix HPC endpoint routing, approval scope, and result delivery**

Exact prepared body: [HPC_PR_BODY.md](HPC_PR_BODY.md).

Compare/create link: https://github.com/KhareLab/PEAT/compare/main...RaghulKS:feat/peat-v2-agent-hpc-integration?expand=1

After GitHub write access is restored, create against `KhareLab/PEAT:main` from **`RaghulKS:feat/peat-v2-agent-hpc-integration`** and assign `drawadiagram`. Recheck the existing PR list immediately before creation to prevent a duplicate.

## Verified remote references

Read through the GitHub connector on 2026-11-30:

| Reference | SHA |
| --- | --- |
| KhareLab/PEAT main | 9deec6d5e59b917eb838e0941aa9a74e572e1490 |
| KhareLab/PEAT feat/peat-v2-agent-hpc-integration | 2061b9a5e93552a462641a5e668bdea94e4cbeed |
| RaghulKS/KhareLab-PEAT feat/peat-v2-agent-hpc-integration | e749c8411bed3cf5fa597929ee906450d8a0786b |

The fork contains upstream main as an ancestor, confirmed locally with `git merge-base`. It is six commits ahead of the upstream feature branch, including the upstream main merge and the three later revisions:

- `683fb1f`: unavailable endpoint notices without stopping PEAT.
- `8f0b779`: consent only for remote work and recovery of valid model-plan fields.
- `e749c84`: portable text artifact handling and authenticated session access coverage.

Upstream feature branch alone omits those revisions. No HPC PR was found by all-state head search, title search, or the full upstream PR collection. The collection contained only merged PRs #1, #7, and #16. A second all-state head search immediately before the create attempt was also empty.

## Review and fresh validation

Created a separate detached worktree at `C:\Users\rghls\Desktop\PEAT-Research-Khare\PEAT-hpc-review` at `e749c84`. The original `PEAT-v2` checkout remained on its existing feature branch and clean. No Wisdom Engine code was included or modified.

Reviewed the revised endpoint resolver and its caller, task settlement, the task-manager submission boundary, coordinator/protocol/orchestrator approval paths, plan validation, runtime notices, frontend notice, artifact persistence, session authorization, and corresponding regressions. Relative to current main, the PR contains 24 files, 1,722 additions and 108 deletions. No material correctness blocker was identified by this focused review; this is not a complete security audit.

Fresh checks on the fork snapshot:

| Check | Result |
| --- | --- |
| Targeted backend regression suite | 194 passed in 87.92 seconds |
| Frontend unit tests | 49 passed, 7 files |
| TypeScript build | Passed |
| Vite production build | Passed |
| Ruff backend/tests | All checks passed |
| git diff --check | Passed |

Backend command (from the review worktree; existing venv reused with backend path explicitly set):

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'backend')
& ..\PEAT-v2\.venv\Scripts\python.exe -m pytest -q tests/test_tasks.py tests/test_approval.py tests/test_graph.py tests/test_auth.py tests/test_api.py tests/test_artifact_encoding.py --basetemp=..\wisdom-prior-work-staging\pytest-valid-temp -o cache_dir=..\wisdom-prior-work-staging\pytest-cache
```

The initial sandboxed async test run stalled and was interrupted. An elevated attempt then reported fixture errors because its temporary-output parent directory did not exist. After creating that parent directory, the complete targeted run passed as reported above. Those earlier attempts are not being represented as code failures or passing runs.

The frontend worktree reuses the already-installed dependencies through a local junction. No dependency downloads or source changes were needed. The Git worktree remains clean.

The historical 489 backend / 49 frontend results were not reused as current results. A collection-only check found 491 currently selected offline tests (503 total; 12 deselected); the full backend suite was not executed for this review. Live remote jobs, paid LLM calls, and browser e2e were not executed.

## GitHub permissions blocker

- The user authorized opening the PR and assigning Mason; no further ordinary permission request is needed.
- The connected GitHub create-pull-request action returned HTTP 403: `Resource not accessible by integration`.
- A collaborator-permission read also returned the same integration-scoped 403.
- The parent task observed GitHub CLI unauthenticated.
- Elevated read-only Git fetch succeeded. This does not provide a GitHub API identity or PR creation rights.
- No branch was pushed, no PR was created, no assignee request was sent, and no merge occurred.

This is an external GitHub integration authorization failure, not an automatic approval-review rejection.

## Current upstream issue implications

[Issue #8](https://github.com/KhareLab/PEAT/issues/8) is open: catalytic positions currently entered by hand need evidence-backed proposals that the user confirms. Its requested prerequisite is an explicit mapping between structure/M-CSA numbering and the protocol's trimmed sequence. The old archived M-CSA code has incompatible return shapes and a >200 MB whole-JSON homologue path. A retrieval prototype should not imply that catalytic residue correctness or numbering has been solved.

[Issue #10](https://github.com/KhareLab/PEAT/issues/10) is open: the literature path reads abstracts, with no explicit distinction between inaccessible full text and a skipped lookup. It requests source DOI extraction, independently failure-tolerant OA resolution, and explicit status carried to the warnings channel without repeating every turn. Evidence ingestion should distinguish abstract-only evidence, found full text, not-found full text, and missing DOI.

## Linode access

Located and read only the narrowly requested October 20 message titled **PEAT items** from Mason. It specifies the PEAT development host, account and repository path, plus a representative Orbit-on-Amarel job direction. Credentials are not copied into this report or the PR.

The private email, host details and credentials are deliberately excluded from this public report.

No `C:\Users\rghls\.ssh\config` exists. A minimal connection using existing credentials, `BatchMode=yes`, `StrictHostKeyChecking=yes`, and an eight-second timeout reached SSH but stopped with:

> No ED25519 host key is known for the supplied host and strict checking was requested. Host key verification failed.

Server identity must be verified through a trusted fingerprint before accepting a host key or attempting password authentication. No key was accepted, no password login was attempted, no remote command executed, and no server configuration, service, repository, or data was changed.

## Scope limits

No full backend, browser, paid-model, or live-HPC verification was performed. Linode remains unverified because its host key is not trusted locally; the review-ready PR remains blocked by GitHub integration write permissions.

