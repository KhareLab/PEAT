# Local metadata and queue scaling check

On 2026-12-04, `scripts/wisdom_storage_profile.py` completed fresh 100-, 1,000-, and 5,000-record cases. Every record was a generated benign software fixture, about 489 UTF-8 text bytes plus metadata, explicitly marked synthetic. There were no sequences, biological procedures, private campaigns, external requests, models, or HPC tasks. This is a local storage experiment, not evidence of scientific usefulness or production capacity.

## Actual measurements

| Records | Direct ingest (s) | Queued enqueue + work (s) | Queue records/s | Direct exact-token median (ms) | Direct common-term median (ms) | Direct DB (MB) | Queued DB (MB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 0.129 | 0.104 + 1.493 | 62.6 | 0.060 | 0.316 | 0.369 | 0.557 |
| 1,000 | 1.061 | 1.071 + 17.147 | 54.9 | 0.071 | 1.986 | 2.839 | 4.588 |
| 5,000 | 6.224 | 10.736 + 147.978 | 31.5 | 0.352 | 37.505 | 13.713 | 22.360 |

MB is decimal (1,000,000 bytes). Each latency group has 50 warm query samples. Exact-token queries select one generated key; common-term queries match nearly all records and return up to five. The complete median, p95, maximum, environment, counts, source-file hashes, and page groups are in [storage-profile.json](storage-profile.json). Query medians on the queued 5,000-record database were 0.180 ms exact-token and 29.352 ms common-term; the difference from the direct database is a warning against treating a single warm run as a stable capacity estimate.

At 5,000 records, FTS pages occupied 4.518 MB in each database. Queue and audit pages occupied 9.372 MB in the queued database. Retaining both the accepted payload and its terminal job/audit history makes this case about 1.63 times the direct database size. A second empty owner index is included because every case checks negative owner visibility.

The queue's extra durable enqueue, claim, evidence transaction, acknowledgement and audit work costs substantially more than reusing one direct Engine connection. The worker currently opens an Engine per update. The declining queue rate at 5,000 records suggests that the current design should be measured and optimized before a sustained high-volume service is promised. No optimization was made during this run. Common-term lexical ranking becomes slower with corpus size, while unique-key lookups remain faster. These are descriptive observations on this host, not causal attribution to a specific SQLite query plan.

## Reproduction and checks

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'backend')
& ..\PEAT-v2\.venv\Scripts\python.exe scripts/wisdom_storage_profile.py --output docs/research/wisdom-phase2/storage-profile.json
```

The script uses standard-library tooling and the existing Wisdom dependencies. Each size uses fresh direct and queued databases in a script-owned temporary directory. Queued cases enqueue and drain batches of 100, within the active-job cap. The script asserts all jobs succeed, replay preserves terminal counts, expected evidence/event counts match, `integrity_check` succeeds, FTS maintenance reports no missing index rows, 50 exact queries resolve the intended fixture, and another owner sees no rows. Per-size results are saved incrementally and `complete` becomes true only after all requested cases finish. No database files are committed.

The successful run used Python 3.12.14, SQLite 3.53.1, Windows 11 AMD64, and a 12-logical-CPU Intel host. It started with about 157.7 GB free on its local scratch volume. Source hashes recorded at the start were checked again after completion and matched. The implementation includes the dedicated Wisdom-database identity guard introduced during Phase II. SQLite connections in the profiler's page inspector close explicitly for Windows portability. A prior full attempt reached cleanup but failed because that inspector had not closed a connection; none of that attempt's lost timing data is used here. An earlier 100-record smoke output is retained separately as a development check, not a replication study.

An attempted cleanup of that first attempt's exact synthetic temporary directory was rejected by the command policy as “blocked by policy.” It may retain about 22 MB at `C:\Users\rghls\AppData\Local\Temp\wisdom-profile-5dilrmyj`; no deletion bypass was attempted. The successful rerun cleaned up its own scratch directory normally.

## Interpretation limits

There is one measured run per size, on a shared workstation with warm filesystem caches. Direct ingest includes Engine initialization and per-record evidence/FTS commits; queue timings separate enqueue from bounded worker processing and include its per-update Engine construction. Storage includes metadata, indexes and retained events/history after a WAL checkpoint. Timed operation groups exclude the independent integrity checks and other inspection work, so adding the displayed times does not equal the script's full wall-clock duration.

There is no memory profile, cold-cache experiment, concurrent load or HTTP throughput test, embedding/graph traversal benchmark, scientific relevance assessment, operational retention test, power-loss test, or production durability claim. The fixture's short and highly repetitive text does not represent every real corpus. Batch time limits remain cooperative. Use the recorded data to guide the next local performance question, not to size a lab deployment.
