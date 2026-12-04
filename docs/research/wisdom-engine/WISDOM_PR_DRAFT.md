# Draft for discussion; do not open upstream yet

Title: **Prototype persistent, provenance-aware Wisdom Engine outside the PEAT loop**

PEAT's current abstract lookup supplies little passage evidence to reasoning and
does not provide an independently callable cross-session evidence layer. This
experimental package stores immutable owner-scoped evidence, index rows, attributed
relationships and retry-safe update events in a separate SQLite database. Optional
FTS5 plus one-hop retrieval and a local authenticated HTTP adapter leave existing
production nodes, Kuzu files and task interfaces untouched.

The deterministic demonstration compares the same frozen synthetic corpus under
both retrieval modes, restarts the knowledge component, and delivers labeled
simulated feedback. Preliminary recall@3 is 0.750 versus 0.875 on eight answerable
questions; one intentionally constructed relationship query accounts for the gain.
Both methods fail the paraphrase case. These are software-mechanism results, not
scientific or production performance claims.

Validation: 30 focused tests for ingestion, metadata, retries, rollback, citations,
interpretations, scoped queries/edges, restart, conflicts, XML parsing and HTTP identity.
Changed Python paths pass Ruff. The live Europe PMC request timed out and its failure
is recorded explicitly; no full article is committed. No cluster jobs or production
deployment were attempted.

Review questions: which real evidence/campaign questions should be the next benchmark,
which context/entity distinctions need curation, and when would dense retrieval or
autonomous updating justify added complexity?
