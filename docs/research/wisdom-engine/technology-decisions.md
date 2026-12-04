# Wisdom Engine: prototype technology decisions

Decision date: 2026-11-30. These are scoped prototype choices, not a final commitment for PEAT. Implementation and measured results must be checked in the accompanying code and benchmark report.

## Candidate matrix

| Candidate | Relevant abstraction | Costs and limits for this prototype | License / maintenance evidence | Decision |
| --- | --- | --- | --- | --- |
| [SQLite FTS5](https://sqlite.org/fts5.html) | Persistent passage index with lexical matching and BM25 ranking; ordinary SQL tables can hold provenance and directed relations. | Requires FTS5 in the installed SQLite build. Lexical matching misses unstated synonyms and concepts. Single-host write contention and authenticated access remain application concerns. | SQLite is [public domain](https://sqlite.org/copyright.html); FTS5 is documented by SQLite. | Use as inspectable, offline baseline. Keep the database separate from existing PEAT data stores. |
| [Microsoft GraphRAG](https://github.com/microsoft/graphrag) / [original paper](https://arxiv.org/abs/2404.16130) | Graph extraction and community summaries for questions spanning a corpus. | Indexing uses LLM processing; official README warns about cost. Its pipeline is much more than this small evaluation needs. | [MIT](https://raw.githubusercontent.com/microsoft/graphrag/main/LICENSE). Current README explicitly says maintenance mode: bug/dependency fixes, no new features or PRs. | Reuse the distinction between local evidence queries and corpus-wide synthesis; defer adoption. |
| [LightRAG](https://github.com/HKUDS/LightRAG) / [paper](https://arxiv.org/abs/2410.05779) | Combined graph/vector retrieval, detailed and broader retrieval, incremental updates and selective deletion. | Entity/relation extraction depends on model quality; adds embeddings, model calls and several storage concerns. Its README calls default file-persisted stores appropriate for small tests, rather than production. | MIT in repository. [Releases page](https://github.com/HKUDS/LightRAG/releases) showed v1.5.8 released November 23; this is an activity signal, not a support guarantee. | Strong later comparator for incremental graph RAG; do not replace the deterministic baseline before measuring a need. |
| [Graphiti](https://github.com/getzep/graphiti) | Episode provenance, temporal facts, incremental graph construction and hybrid retrieval. | Requires graph storage, LLM and embedder. README assigns service/tenancy/access-control operations to the integrator. Embedded options exist, so a separate database server is not an absolute requirement. Automatic invalidation of facts needs careful scientific interpretation. | Apache-2.0 in repository. [Release history](https://github.com/getzep/graphiti/releases) includes recent core and MCP updates; release notes explicitly discuss group-isolation fixes. | Reuse temporal/provenance ideas; evaluate later if evolving facts justify its operational footprint. Do not treat group IDs alone as user authentication. |
| [W3C PROV-DM](https://www.w3.org/TR/prov-dm/) / [overview](https://www.w3.org/TR/prov-overview/) | Interchange vocabulary for entities, activities, agents, derivation and attribution. | A provenance model, not retrieval software or a truth checker. Full RDF/OWL infrastructure is unnecessary for a first prototype. | W3C Recommendation for PROV-DM; overview is a Working Group Note. W3C document terms apply, rather than a runtime dependency license. | Use a small conceptual mapping. Do not claim standards conformance without serialization/constraint validation. |

Software maintenance and releases are point-in-time observations. No framework performance claims were independently reproduced here. Upstream descriptions of quality/latency are not PEAT benchmark results.

## Minimal architecture decision

**Choose an independently callable evidence/relationship component with its own durable store.** Its core contract should accept source-backed observations and return bounded evidence records with stable citations. It should not require conversation state, an LLM key, a campaign simulator or HPC connectivity. The same operations can later be exposed through an authenticated network adapter.

Separate authoritative content from retrieval indexes: source metadata and immutable evidence first, derived interpretation separately, searchable index only after successful persistence. Keep transaction boundaries explicit. Artifact URIs and digests should reference large outputs rather than copying their payloads into reasoning state. These are design requirements to verify, not a claim that every one is implemented.

An evidence-backed relationship can initially be a normal SQL row with subject, predicate, object and supporting evidence ID. This preserves the ability to exchange the backend later. Bounded traversal and explicit normalized identifiers are enough to test whether relationships help; a specialized graph database is not a prerequisite.

## Provenance mapping and scientific context

| Prototype concept | PROV-inspired role | Additional scientific information needed |
| --- | --- | --- |
| Source document / passage / observation / artifact | Entity | Source URI or DOI, section/locator, version or digest, access status, evidence category, owner/scope |
| Ingestion, analysis or hypothesis construction | Activity | Method, tool/version, campaign, timestamp, input and output references |
| Researcher, PEAT, external workflow | Agent | Authenticated principal, authority to publish/share, author versus submitting system |
| Interpretation supported by passages | Derivation | Explicit evidence IDs and reasoning category; support must be assessed separately |

Do not flatten a condition-specific result into an unconditional protein fact. Future schema work should preserve protein identity, sequence numbering/reference, species, assay, units, conditions and whether the value is measured or predicted. A numeric LLM confidence is not calibrated scientific uncertainty.

Contradiction should initially mean retaining and surfacing competing evidence. A later statement need not invalidate an earlier one: different assay conditions or biological contexts can explain the difference. Automated belief revision requires an explicit policy and evaluation.

## Service and privacy boundary

An in-process library or CLI can establish independence of the storage/query abstraction. It does not establish deployed multi-user service security. A future network service needs authenticated principals, authorization on ingestion and every retrieval/traversal, bounded request sizes, concurrency policy, operational monitoring and deployment tests.

Apply visibility checks to both evidence and relationships before ranking/traversal, not just to final displayed passages. A hidden edge or its identifier can reveal private campaign existence. Test cross-owner writes, known-ID lookup, graph expansion and process restart separately.

Use explicit update calls now. A scheduler may later invoke the same bounded maintenance operation; an update hook alone is not autonomous scheduling. Avoid a second writer to PEAT's existing graph database. The future owner service should serialize mutations or use a backend designed for the required concurrency.

## Decisions deliberately left open

- Which normalized entity/relationship schema actually helps researchers across campaigns?
- Whether aliases, dense passage retrieval or graph expansion best resolve concept-level queries.
- Whether temporal validity should describe biological truth, publication statements, observation times or all three.
- When corpus size and write concurrency justify a shared database service.
- Whether goal-directed independent research adds value beyond a reliable evidence service.

Skipped: heavyweight framework installation, graph embedding training, RDF export and production deployment. Main risk: a small synthetic benchmark can validate persistence/retrieval mechanics while providing little evidence about real scientific utility.
