# Where knowledge lives in PEAT

The existing PEAT coordinator keeps control of its sessions and artifacts. The experimental service owns a separate SQLite file. The opt-in chat bridge and standalone HTTP adapter both call the same owner-scoped evidence core. The CPU encoder runs in the evaluation process. The running PEAT chat path uses lexical retrieval.

### 1. Existing PEAT

```mermaid
flowchart LR
  UI[React UI] -->|HTTP and SSE| App[FastAPI plus LangGraph]
  App --> Deps[Runtime dependencies]
  Deps --> TM[Task manager]
  TM --> Orbit[Orbit broker] --> HPC[HPC endpoint]
  App --> LLM[Configured LLM endpoint]
  Deps --> Lake[Kuzu provenance, SQLite scores, Parquet, artifacts]
```

### 2. Phase I evidence loop

```mermaid
flowchart LR
  Demo[Controlled caller] --> Engine[Scoped Engine]
  Engine --> Store[(Evidence, events, FTS5, explicit edges)]
  Store --> Hits[Ranked passages plus evidence IDs]
  Hits --> Demo
```

### 3. Implemented Phase II service

```mermaid
flowchart LR
  Caller[Independent caller] --> API[Bearer-authenticated FastAPI]
  API --> Queue[Bounded durable queue]
  Queue --> Worker[Separate local worker process]
  API --> Engine[Owner-scoped evidence core]
  Worker --> Engine
  Chat[Authenticated PEAT turn] --> Bridge[Explicit chat commands] --> Engine
  Engine --> DB[(Dedicated SQLite WAL)]
  Study[Offline neural benchmark] --> Engine
```

### 4. Scientific ingestion

```mermaid
flowchart LR
  PDB[Fixed archive endpoints] --> Verify[Verify identity and rights]
  JATS[Selected article XML] --> Verify
  Verify --> Norm[Render metadata or select attributed paragraph]
  Verify --> Fail[Record failed acquisition or exclude]
  Norm --> Freeze[Freeze passages, links and judgments with hashes]
  Freeze --> Index[Owner-local evidence and search index]
```

### 5. Evidence and interpretations

```mermaid
flowchart LR
  Section[Archive method section] -->|REFERENCES| Entry[Archive entry summary]
  Receipt[Simulated receipt] -->|DERIVED_FROM| Section
  Interpretation[Proposed interpretation] -->|DERIVED_FROM| Receipt
  Flag[Contrary receipt] -->|CONTRADICTS| Receipt
  Revision[Contested revision] -->|SUPERSEDES| Interpretation
```

Each immutable evidence ID binds owner and canonical payload, including version and context. The separate content hash covers passage text. Source IDs identify external records and sections. A content hash alone cannot establish identity, currency or scientific correctness. Literature retains its authorship, DOI, location, rights and source URL. Archive metadata carry a provider, accession, section and rights statement. A campaign receipt retains the supporting passage ID. Computation, human annotation, simulation and interpretation have distinct kinds. A submitted kind is an attribution supplied by a writer, not proof that it is authentic.

Evidence for every edge and both endpoints must resolve in the same owner scope. A REFERENCES link records section membership. DERIVED_FROM records the basis of a later statement. CONTRADICTS asks for inspection of incompatible records in context. SUPERSEDES designates a specific earlier interpretation while preserving it. The operational hypothesis in the demonstration has a proposed revision, a contested revision and their sources. No statistical learning or scientific consensus follows from these links.

### 6. Retrieval and answering

```mermaid
flowchart LR
  Evidence[Authorized persisted records] --> Lex[Owner-local BM25]
  Evidence --> Dense[MiniLM benchmark snapshot]
  Lex --> Graph[Optional one-hop expansion]
  Lex --> RRF[Reciprocal rank fusion]
  Dense --> RRF
  RRF --> Route[Optional exact accession route]
  Lex --> Route
  Route --> IDs[Ranked citation IDs]
  IDs --> Answer[Explicit selection of records and field]
  Answer --> Output[Source value, locator, abstention or review flag]
```

The standalone API accepts one to eight selected evidence IDs and a field via `POST /answers`. `passage` returns the first 600 characters with offsets into stored text. Other supported fields include DOI, section, access, accession, provider and license. A missing field can yield an abstention. Partial coverage and visible conflicts have distinct statuses. Independent source truth, implicit disagreements and recursively invalidated descendants remain open research questions. Review checks cover the selected record and immediate supports, with at most 100 explicit challenge edges per record.

### 7. Worker lifecycle

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running
  queued --> cancelled
  running --> succeeded
  running --> failed
  running --> retry
  retry --> running
  retry --> cancelled
  running --> dead_letter
```

Expired leases can be reclaimed. Persisted event IDs deduplicate replay after a worker commits evidence but loses its acknowledgement. The caller or an external scheduler starts a bounded worker. See [queue operations, ownership and recovery](JOBS.md).

### 8. Cross-campaign information exchange

```mermaid
sequenceDiagram
  participant A as Campaign A
  participant S as Local HTTP service
  participant W as Offline worker
  participant B as Campaign B
  A->>S: Enqueue simulated receipt for a public archive passage
  Note over S: Service exits
  W->>W: Claim receipt and persist evidence to the same DB
  Note over S: New process opens the DB
  B->>S: Retrieve source and check receipt ID and digest
  S-->>B: Reusable receipt, or referral when flagged
```

### 9. PEAT integration

```mermaid
flowchart LR
  Login[PEAT cookie and session ownership] --> Turn[Trusted TurnContext]
  Turn --> Command[Coordinator handles explicit command]
  Command --> Async[Deps dispatches using asyncio.to_thread]
  Async --> Catalog[Check selected artifact belongs to this session]
  Catalog --> Record[Commit SQLite catalogue receipt]
  Record --> Writer[Existing PEAT GraphStore]
  Writer --> Receipt[EvidenceReceipt with opaque SQLite ID]
  Receipt -->|CATALOGUED_IN| Campaign[Existing session campaign]
  Async --> Search[Query within signed-in user scope]
  Search --> SSE[Bounded source excerpts in chat]
```

Set `DESIGNAGENT_WISDOM_DB` to a dedicated writable research path in an auth-enabled development instance. Search with `/evidence archive audit`. Index a chosen artifact via `/index-artifact <id>` from its owning session. When disabled, ordinary routing continues. An active confirmation/protocol turn retains precedence.

Chat labels derived interpretations and shows up to three supporting IDs with a count of any remaining references. Use `/evidence <full evidence ID>` to inspect one cited record, including its DOI when supplied. An exact ID resolves only within the signed-in owner's workspace. Missing and inaccessible IDs produce the same empty result without falling back to keyword search. Review the source before accepting a claim.

PEAT checks the signed-in user's session ownership before the turn and verifies the selected artifact belongs to that session. SQLite stores an annotation containing the catalogue ID, title, URL, session and creation metadata. The original file stays in PEAT's artifact store. The existing locked Kuzu connection links the annotation's opaque evidence ID to the session's existing campaign. The ID binds the owner and immutable receipt payload. Kuzu receives no artifact title, body, path, credentials or username through this link. A campaign association records catalogue context only. It establishes neither a particular task as the artifact's producer nor the validity of a claim.

SQLite and Kuzu commit separately. A missing campaign leaves a searchable receipt and creates no placeholder nodes. A graph failure leaves the link unconfirmed. Repeat the same indexing command after the campaign exists or the graph recovers. An unchanged receipt reuses its ID and merges one edge, even after a lost acknowledgement. The first indexing call creates the optional graph tables through PEAT. The standalone API and worker never open Kuzu. Resolve any receipt ID through the authenticated owner's SQLite scope. Treat both stores and chat history as protected data.

### 10. Proposed deployment topology

```mermaid
flowchart LR
  Scientist[Scientist] -. broad goals .-> PEAT[PEAT]
  PEAT -. scoped service identity .-> Wisdom[Independent hosted Wisdom service]
  PEAT -. focused campaign goals .-> AuCam[AuCam inside HPC allocation]
  AuCam -. parameters and telemetry .-> Workflows[IMPRESS-A and Pinocchio campaign workflows]
  Workflows -. authorized receipts .-> Wisdom
```

All dotted connections above are roadmap proposals. Service authentication, job receipts and storage ownership can be evaluated locally today. Federated service identities, grant revocation, deployment supervision, shared-group semantics, backup policy and authorized real campaign inputs need explicit design and operational validation.
