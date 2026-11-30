# Architecture and integration boundaries

Inspected against upstream `9deec6d5e59b917eb838e0941aa9a74e572e1490` on 2026-11-30.
The source paths below identify owning code; deployment statements in existing
plans were read as historical records, not independently verified live behavior.

## Current PEAT

```mermaid
flowchart LR
  UI[Web UI] -->|SSE and HTTP| API[FastAPI app]
  API --> Nodes[LangGraph coordinator and specialist nodes]
  Nodes --> Deps[Deps]
  Deps --> Tasks[TaskManager]
  Tasks --> Query[Query REST interfaces]
  Tasks --> Local[Local workers]
  Tasks --> Orbit[Orbit or Globus HPC interface]
  Orbit --> HPC[External workflows]
  Deps --> History[DesignHistory]
  History --> Kuzu[Kuzu campaigns and provenance]
  History --> SQL[SQLite scores and analysis]
  History --> Parquet[Parquet curated data]
  History --> Blobs[Artifact and blob files]
```

`graph/deps.py` supplies tasks, history, artifacts and per-turn settings. Nodes are
closures over these dependencies. `tasks/manager.py` and interfaces separate quick
submission from later task completion. `lake/store.py` fronts Kuzu, SQLite and
Parquet; `lake/graph.py` serializes its Kuzu connection with a lock. The Wisdom
prototype opens none of these files or services.

`tools/literature.py` searches Europe PMC core records with abstracts (default five),
selects up to four scored sentences, and collects mutation strings by regex. This
does not determine whether a mutation's effect is favorable, unfavorable or conditional.
`graph/nodes/coordinator.py:state_digest` includes `n_literature`, rather than passages.
`graph/nodes/interpreter.py:_context` passes at most five titles, years and relevance
labels, rather than article passages. These claims were checked against current main.

On archived `archive/fix/rag_nodoi`, `graph/analysis/oa_resolver.py` uses Unpaywall,
OpenAlex and Crossref, and both it and `data_fetch.py` use a default `max_chars=10000`.
The archive is historical context, not a current production ingestion capability.
Current open issues [#8](https://github.com/KhareLab/PEAT/issues/8) and
[#10](https://github.com/KhareLab/PEAT/issues/10) add important numbering/confirmation
and explicit access-status requirements; neither issue is solved by this experiment.

## Executed prototype

```mermaid
flowchart LR
  A[Caller A simulation] -->|query| Core[Wisdom Engine core]
  Public[Attributed RCSB annotation] -->|ingest| Core
  Campaign[Explicitly simulated campaign] -->|apply_update| Core
  Core --> DB[(Separate SQLite evidence, FTS, events, edges)]
  B[Caller B after restart] -->|query| Core
  Core -->|passages, citations, paths| B
  HTTP[Optional authenticated HTTP adapter] --> Core
```

Remove `demo.py` and the core and HTTP adapter still function. The core accepts no
LangGraph state or session handle. Campaign identifiers are contextual metadata,
not the lifetime or identity of the service. No automatic calls into production
coordinator, interpreter or TaskManager were added.

## Future deployment, not implemented integration

```mermaid
flowchart LR
  Scientist[Researcher] --> PEAT[PEAT reasoning agent]
  PEAT -->|bounded query and authorized session learnings| Wisdom[Independent Wisdom service]
  Researcher[Other authenticated research clients] --> Wisdom
  PEAT --> AuCam[AuCam campaign coordinator]
  AuCam --> Workflows[IMPRESS-A, labeler, Pinocchio workflows]
  Workflows -. authorized observations and artifact references .-> Wisdom
  Wisdom --> Durable[(Durable evidence and provenance)]
```

AuCam and the subordinate workflows are conceptual external clients here, not
implemented services. Proposed PEAT adapter: authenticate using existing `app._user`,
derive the principal from the resulting `User.id` or trusted `current_turn.user_id`,
and inject a Wisdom client through `Deps`. Wrap synchronous operations with
`asyncio.to_thread` and retain bounded evidence references outside bulky state.
Do not accept request-body owners, infer campaign ownership from arbitrary text,
or silently share all `DesignHistory.related_past_designs` across users. Authorization
needs an explicit audit when integrating this new store with the existing lake.

## Ingestion and retrieval lifecycle

```mermaid
flowchart TD
  Input[Untrusted evidence or observation] --> Validate[Validate type, size, context and provenance]
  Validate --> Begin[Begin SQLite immediate transaction]
  Begin --> Retry{Known owner-scoped event ID?}
  Retry -->|same payload| Prior[Return original record]
  Retry -->|different payload| Reject[Reject and roll back]
  Retry -->|new| Persist[Insert immutable evidence]
  Persist --> Index[Insert FTS row, scoped edges and event]
  Index --> Commit[Commit together]
  Query[Bounded query from trusted principal] --> Lexical[FTS5 with owner predicate before LIMIT]
  Lexical --> Hop[Optional one-hop scoped edge expansion]
  Hop --> Output[Passages, metadata, category and provenance path]
```

`apply_update` is independently callable and event-driven; a broker is unnecessary.
Events with identical IDs/payloads are safe to retry. A changed payload under the
same event ID fails. Evidence IDs hash the owner and complete canonical payload;
identical ingests deduplicate, while changed source/context/version remains distinct.
`content_hash` separately identifies equal passage text. Equal text from different
sources retains distinct provenance records; this is not cross-source blob deduplication.

Index rows and evidence share one SQLite transaction. An invalid relationship
rolls back its evidence, FTS row and event. Supporting IDs and all relationship
endpoints/provenance must already exist within the authenticated owner's scope.
`revision` plus `SUPERSEDES` can express an explicit update without deleting history.
No automatic latest-version filter is imposed on scientific retrieval.

## Scientific and security contracts

- Categories distinguish literature, annotations, computations, human observations,
  agent interpretations, and synthetic material. Synthetic evaluation records also
  carry fixture/simulation metadata. Interpretations require scoped support IDs;
  the engine verifies references, not scientific entailment.
- `context` retains assay/species/conditions when supplied. There is no automatic
  biological normalization or equivalence across numbering schemes or assays.
- `CONTRADICTS` preserves both endpoints. Relationships are submitted assertions,
  not automatically established biological truths. Retrieval surfaces their direction
  and attribution; expansion explores either endpoint without reversing the claim.
- Query size is capped at 2000 characters, 64 tokens, and 1–50 results. Relationship
  listing exposes at most 100 deterministic edges per evidence record. Expansion is
  one hop; it can displace useful lexical hits and is not always an improvement.
- SQL predicates filter owner before return limits; lookup, status, support validation
  and traversal also enforce owner. Each owner has a separate FTS partition, so BM25
  scores and rankings exclude other owners' corpus statistics. A review identified
  and corrected the original shared-index statistical leak. Schema version 2 can
  rebuild a missing owner partition from immutable v1 evidence without discarding it.
  These partitions share a database file; this is not database-operator isolation.
- The local HTTP adapter maps bearer credentials to owners server-side. The library
  constructor trusts its host application and is not an authentication boundary.
  An operator with database access can inspect all scopes. No public-sharing workflow
  or independent production authorization audit is included.
- Source text is stored as data. Nothing executes it, generates prompts from it, or
  downloads its artifact references. Production prompt-injection defenses for a future
  LLM adapter still require evaluation. TLS, quotas, request-body limits, credential
  lifecycle, backup/recovery and service operations remain deployment work.
- `maintenance()` checks SQLite integrity and missing index rows. It is an explicitly
  callable hook; no autonomous refresh or periodic scheduler is running.

The separate SQLite store and standard-library retrieval keep this prototype small.
The [technology matrix](technology-decisions.md) records why learned graph embeddings,
dense retrieval, external graph servers and multi-agent frameworks were deferred.
