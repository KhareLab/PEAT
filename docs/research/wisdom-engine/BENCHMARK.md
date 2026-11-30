# Frozen synthetic benchmark

The specification was written and committed as `7d3ea2b` before the implementation
and before running retrieval. An initial calendar placeholder was corrected to
`frozen_date` after implementation to avoid implying an observed midnight timestamp.
Corpus, queries, edges and relevance labels remain unchanged from `7d3ea2b`.
The current exact SHA-256 is
`DF47B57459E2CAA34AFDCF75A8823539A4DC395D86AD68D2A6831AFE3A115370`.
Retrieval has not been tuned after results were seen.

All 11 records are invented software fixtures. Source identifiers beginning
`SYN-` do not identify actual papers, people, computational runs, or scientific
observations. Eight questions are answerable and two require abstention. Both
modes ingest the same corpus and use `top_k=3`; only explicit one-hop relationship
expansion differs. The interpretation fixture's supporting evidence IDs are
resolved from its predeclared `DERIVED_FROM` edge during ingestion.

| Metric | Lexical | Relationship |
| --- | ---: | ---: |
| Macro recall@3 | 0.750 | 0.875 |
| Macro precision@3 | 0.333 | 0.375 |
| MRR@3 | 0.750 | 0.813 |
| Hit rate | 0.750 | 0.875 |
| Citation record resolution | 1.000 | 1.000 |
| Private leakage | 0 | 0 |
| Unsupported/private abstention accuracy | 1.000 | 1.000 |

Precision divides relevant returned records by three, including unused slots.
Recall, precision, MRR and hit rate are macro averages over eight answerable
questions. Citation resolution checks that each returned evidence ID resolves in
the querying owner's store and carries a source ID and content hash. It does
not validate external publications, scientific claims, source truth, or answer
faithfulness. Leakage counts returned records belonging to another owner.
Abstention means an empty retrieval result; no language model generates answers.

The graph gain comes from one deliberately constructed relation-only question:
the query matches the computation identifier, while the relevant interpretation
contains no matching identifier. Lexical retrieval misses this target; the
predeclared explicit edge retrieves it at rank two. Both modes fail the
predeclared semantic paraphrase question. Neither implements semantic embeddings
or synonym expansion. This tiny, hand-authored benchmark does not establish
general graph superiority. There is no independent held-out corpus.

`results.json` contains every query, relevance label, returned source ID,
provenance, access limit, context, path, failure, and measured latency. Latency is
a single local run on a tiny database, with lexical mode first; cache state and
hardware affect it, so it is not a performance comparison. The SVG only plots
retrieval quality metrics.

The closed-loop demonstration uses a separate temporary persistent database. A
scripted policy selects `advance`, closes and reopens the engine, then ingests a
new explicitly simulated observation with a higher revision. The same policy
selects `pause_for_review`. Assertions verify restart persistence, retry
idempotency, and preservation of earlier evidence. There is no LLM reasoning,
scientific experiment, live provider, broker, HPC job, or external adapter in this
demonstration.

Run from the repository root in PowerShell:

```powershell
$env:PYTHONPATH='backend'
..\PEAT-v2\.venv\Scripts\python.exe -m designagent.wisdom.demo
..\PEAT-v2\.venv\Scripts\python.exe -m unittest discover -s tests -p test_wisdom_engine.py -v
```

Use any Python environment with the repository's Pydantic dependency; the
interpreter path above reuses the adjacent development checkout. Temporary
databases live under repository-local `.tmp` and are removed after execution.
The demo regenerates only its results JSON and SVG; it never rewrites the frozen
specification.
