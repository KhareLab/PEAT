# Independent Phase II boundary review, 2026-12-04

Scope: the signed-in PEAT evidence bridge, local service identity, durable jobs, metadata answer extraction, interpretation review warnings, and the simulated cross-session demo. This is a focused implementation review, not an external security audit or scientific validation. Parent-task changes were actively progressing during inspection; checks below state the behavior actually observed.

## Verified boundaries

- PEAT `Deps.wisdom_reply` uses the trusted current turn's user ID and the operator-selected `wisdom_db`. A request cannot set the path or owner. The feature is disabled when the path is unset. The existing chat API enforces session ownership before reaching the coordinator. Anonymous or absent turn identity is refused.
- `/index-artifact` checks the artifact catalogue record's session against the authenticated selected session. It writes a metadata receipt (kind, title, timestamp and artifact URL), without reading artifact bytes or storing the server filesystem path. `/evidence` searches the same authenticated owner across that owner's sessions. The fixture test proves wrong-session indexing and foreign-owner retrieval are refused.
- Bridge excerpts are indented Markdown literal blocks. Source content does not reach a model, command runner or automatic network fetch through this path. URL and artifact reference strings are references, not capabilities. The standalone service binds loopback, and all data/job/answer endpoints use operator-provisioned bearer identity.
- Queued updates allow one `Evidence` plus the existing relationship enum. There is no command, arbitrary job type, network task or HPC executor. Queue payloads, active jobs, claim attempts, lease length, batch count, result counts and cooperative batch duration are bounded. History and terminal payload retention are currently unbounded over the lifetime of the database; this is disclosed in `JOBS.md` and needs an operator retention policy before long-term service use.
- SQLite claims serialize across independent connections. Stale tokens cannot acknowledge a newer lease. Engine event IDs provide idempotent effects across a commit-before-ack restart. Running cancellation is refused and does not pretend to reverse persisted evidence. API snapshots omit lease credentials and payload bodies.
- Grounded answers select only an explicitly requested source field or a literal passage prefix. They return a source ID, evidence ID, content digest and locator. Missing fields abstain; another owner's known IDs do not resolve. `source_reported` describes source extraction and must not be interpreted as scientific truth or independent entailment verification.
- The answer implementation now checks explicit contradictory/superseding edges on the requested record and its immediate `supports`. The earlier review concern that immediate disputed support was ignored was corrected during the parent task. An independent synthetic reproduction returned `review_required` both for a directly disputed receipt and its dependent interpretation. This is one-hop support inspection, not recursive truth maintenance across arbitrary lineage.
- The cross-session demo uses real public metadata as source material but synthetic audit receipts, interpretations and decisions. Its reuse/check/escalation decision is a prespecified Python rule, not a learned policy, model discovery, clinical conclusion or successful biological campaign. Revisions are explicitly registered by the demonstration; the system does not autonomously invent or scientifically validate them.

## Focused execution

The following actual local check passed after the immediate-support correction:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'backend')
& ..\PEAT-v2\.venv\Scripts\python.exe -m pytest -q tests/test_auth.py::test_wisdom_commands_use_the_signed_in_owner_and_selected_session tests/test_wisdom_grounding.py tests/test_wisdom_jobs.py tests/test_wisdom_service.py -o cache_dir=.tmp/review-pytest-cache
```

Result: **19 passed in 9.42 seconds**. These include current service/queue validation tests; no real endpoint, paid model, or HPC task was involved. Grounding and queue were also checked separately earlier (17 passing tests at that source state).

No serious unresolved authorization or command-execution defect was found in these reviewed paths. The dedicated-database identity guard was added concurrently by the parent task; its acceptance of legacy databases depends on recognized table names, so it is an operator misconfiguration guard rather than cryptographic assurance about a malicious database file. This review did not independently audit SQLite internals or treat a locally writable database as an untrusted input.

## Limits to preserve in reports

The standalone token map does not implement PEAT production login, token rotation, TLS, rate limiting or ingress body-size enforcement. Request schema validation follows JSON decoding; stored payload bounds do not replace an HTTP ingress limit. Worker time budgets are checked between local operations and do not preempt an individual transaction. A lease can expire while a worker is still computing; duplicated processing is possible even though database effects remain deduplicated. Dead-letter state may follow a successful evidence commit and failed acknowledgement, so operators must inspect stable event/evidence IDs before manual intervention.

Retrieval scores are ranking values. Citation resolution and literal extraction do not prove a biological claim. The bounded graph traversal and immediate-support review do not establish recursive consistency or complete scientific evidence coverage. The scaling measurements in `storage-profile.json` use synthetic metadata and single-writer operation; they do not measure dense embeddings, graph traversal, production concurrency, patient data, scientific utility, or resilience to power loss.
