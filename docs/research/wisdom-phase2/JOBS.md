# Durable local evidence updates

The queue processes one permitted operation: a validated `Evidence` record plus up to 100 allow-listed provenance relationships. It does not interpret instructions, run commands, fetch URLs, call models, or submit HPC jobs. An authenticated caller's configured owner supplies the scope; request bodies cannot choose an owner. A local CLI worker is a trusted operator process.

## Service and independent callers

From the repository root, use an existing Wisdom-capable Python environment and set `PYTHONPATH=backend`. Provision `WISDOM_DB`, `WISDOM_OWNER`, and a private `WISDOM_API_TOKEN` of at least 24 characters. The example `development.env.example` contains names and placeholders only. Run:

```powershell
python -m designagent.wisdom.service
```

The service binds to `127.0.0.1:8011`. Every data or job endpoint uses `Authorization: Bearer <operator-provisioned token>`. `create_app(path, {token_a: owner_a, token_b: owner_b})` supports independent trusted callers without a PEAT chat session. This is a local development adapter, not production identity management.

| Method | Path | Effect |
| --- | --- | --- |
| POST | `/jobs` | Persist an approved Update; return 202 and stable job status |
| GET | `/jobs` | List this owner's first 50 jobs; `limit` is 1–100 |
| GET | `/jobs/status` | Owner-scoped state counts and permitted operation |
| GET | `/jobs/{job_id}` | Status, result evidence ID, attempt count and audit history |
| POST | `/jobs/{job_id}/cancel` | Cancel an unclaimed queued/retry job |
| POST | `/updates` | Existing synchronous idempotent update |
| GET | `/status` | Existing evidence/index service status |

Job snapshots omit the payload and lease token. Looking up or cancelling another owner's known job identifier returns 404. Reusing an event identifier with a different payload returns 409. Unknown owner/command/job-type fields are rejected by schema validation. An authenticated writer's enqueue action authorizes this bounded evidence operation; it is not approval for a scientific conclusion.

Example `POST /jobs` body:

```json
{
  "event_id": "approved-fixture-1",
  "evidence": {
    "source_id": "local-software-fixture",
    "title": "Synthetic demonstration only",
    "text": "This observation exercises persistence; it is not a biological result.",
    "kind": "synthetic",
    "campaign_id": "queue-demonstration",
    "context": {"simulated": true}
  },
  "relationships": []
}
```

Python callers use the same contract:

```python
from designagent.wisdom.engine import Evidence
from designagent.wisdom.jobs import JobQueue, Update

with JobQueue(".tmp/wisdom-dev.sqlite3", owner="trusted-owner") as queue:
    job = queue.enqueue(Update(
        event_id="approved-fixture-1",
        evidence=Evidence(source_id="fixture", title="Synthetic example",
                          text="Synthetic persistence observation", kind="synthetic"),
    ))
    processed = queue.run(max_jobs=1, max_seconds=5)
    print(queue.get(job["job_id"]))
```

## Bounded worker and scheduling

```powershell
python -m designagent.wisdom.jobs --db .tmp/wisdom-dev.sqlite3 --owner trusted-owner --max-jobs 10 --max-seconds 30
```

The worker drains currently eligible jobs and exits; it never waits indefinitely. Maximum jobs is 1–100, batch deadline is 1–300 seconds, and claims lease for 60 seconds by default. The deadline is checked between local operations: it is not a hard preemption mechanism. SQLite has a ten-second connection busy timeout. Payload fields are bounded, canonical persisted updates cannot exceed 512,000 bytes, and each owner can have at most 1,000 active jobs. HTTP parsing still relies on the local server; a production ingress must enforce a request-body limit before decoding.

For scheduled mode, an operator scheduler may invoke this finite command against a preapproved Update JSON file:

```powershell
python -m designagent.wisdom.jobs --db .tmp/wisdom-dev.sqlite3 --owner trusted-owner --enqueue-file docs/research/wisdom-phase2/approved-update.example.json --schedule-id approved-local-fixture --max-jobs 10 --max-seconds 30
```

Each name deduplicates within a UTC hourly slot. Repeated invocations register one job; changing the payload in that slot is a conflict, and the next slot creates a new event. Python `enqueue_scheduled` accepts explicit intervals of 60–86,400 seconds. No operating-system schedule is installed by this change. The example reprocesses a synthetic local fixture and performs no network refresh. Schedule only operator-approved files; keep schedule names and intervals stable. An invocation records a durable queued audit event even if a worker is interrupted.

## Delivery and recovery model

States are `queued`, `running`, `retry`, `succeeded`, `failed`, `cancelled`, and `dead_letter`. A SQLite `BEGIN IMMEDIATE` transaction serializes claims across independent workers. A random lease token prevents stale workers from acknowledging a newer claim. Each claim consumes one of three attempts. Operational failures retry after 2 then 4 seconds; retries are eligible only when a later bounded invocation runs. Invalid owner/provenance relationships fail terminally and roll back evidence/index/event writes. Exception details are not persisted; classifications are `invalid_update`, `processing_error`, and `lease_exhausted`.

Evidence, index and event effects use `Engine.apply_update` in one engine transaction. The job acknowledgement is a separate transaction. If a process dies between them, the expired lease is reclaimed and the same event safely replays. This is at-least-once delivery with idempotent database effects, not exactly-once distributed execution. If all three workers abandon their leases, the job dead-letters; evidence may already exist after an acknowledgement failure, so operators should inspect the stable event/result before manual intervention. No automatic dead-letter requeue or deletion is provided.

Cancellation is intentionally restricted to queued/retry states. Running and terminal jobs return 409: cancellation does not interrupt an in-flight transaction or undo evidence already committed. A lease may expire during a slow local operation; duplicate work remains possible, but event deduplication prevents duplicate scientific records and stale acknowledgements are refused. Queue/audit history is retained and currently has no automatic retention policy.

## Validation

`tests/test_wisdom_jobs.py` covers independent concurrent claims, the commit-before-ack crash window, stale acknowledgements, exhausted leases, bounded retries and private-error sanitization, invalid-edge transactional rollback, queue ownership, cancellation, limits, scheduled deduplication, authenticated HTTP isolation, and a fresh-process offline CLI restart. Existing `tests/test_wisdom_service.py` remains compatible.

No live model, network, HPC, laboratory, or production service is involved in these checks.
