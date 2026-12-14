# PEAT Wisdom Engine Phase II research report

December 4, 2026 · Exploratory feature branch · [Retrieval figure](retrieval_comparison.png)

### 1. Executive summary

PEAT can now retrieve an owner-scoped, source-linked observation after the original local service exits. In a metadata-review simulation, a later caller reused an exact matching receipt and referred conflicting receipts for review. On a frozen scientific archive benchmark, accession-aware rank fusion achieved 0.892 recall@3. All six methods retrieved candidates for all four unsupported questions. The strongest case for a lab pilot is a narrow, auditable information task with an explicit abstention rule.

### 2. Progress since Phase I

Phase I established immutable evidence, transactional ingestion, owner-local FTS5, attributed links and an eight-query synthetic comparison. Its original demo reproduced recall of 0.750 and 0.875. Phase II adds real public records, a different benchmark, actual neural inference, a durable worker, source-field answers, an authenticated PEAT chat integration, and a cross-process demo. The two benchmarks have different populations and denominators.

### 3. Research findings

Identifier routing explains a substantial part of the improvement. Standalone dense retrieval lost to lexical retrieval on aggregate. One-hop graph expansion helped one test question, hurt another and left aggregate recall unchanged. A successful citation lookup tells us where a claim came from. Determining whether a source justifies a scientific conclusion requires a separate judgment. [Methods and per-category results](RETRIEVAL.md) · [Literature and technology decisions](RESEARCH.md)

### 4. Scientific corpus

The snapshot contains 30 deterministic annotations from six public PDB entries and six selected passages from two open-access articles. There are eight distinct source accessions, 14 distinct stored identifier strings including short/prefixed PDB aliases, and 24 attributed same-entry reference edges. PDB metadata are CC0. The article records carry their respective attribution notices and paragraph locators. No sequences, coordinate files or private lab outcomes were acquired. The 12 development and 24 test questions are assistant-authored and source-inspected. Seven target passage IDs overlap splits. The planned source-family separation was not achieved. The actual study holds out questions. [Corpus, authors and licenses](CORPUS.md) · [Input hashes](freeze.json) · [Acquisition validation](acquisition-validation.json)

### 5. Architecture

The coordinator handles explicit requests, the engine owns a dedicated SQLite database, and the standalone service maps authenticated requests to trusted owner scopes. Every indexed artifact receipt points back to the PEAT catalogue. Model weights and artifact bodies stay outside graph checkpoints. See the diagrams for the distinction between the running local service, the existing PEAT lake and the proposed HPC campaign interfaces. [Architecture and representation](ARCHITECTURE.md)

### 6. Implementation status

| Status | Scope |
|---|---|
| Implemented and exercised | Source acquisition, fixed passage extraction, explicit identifier normalization, edge provenance, six retrieval configurations, durable delivery/restart, local multi-caller service, signed-in PEAT chat, source-field answers, human inspection viewer. |
| Limited validation | Read-only metadata review across simulated campaigns. Exact field and passage copying, one-level challenge detection and synthetic receipts are inspectable. Independent review of meaning remains pending. |
| Proposed | Real campaign feedback, a scientifically validated procedural policy, production remote ingestion, shared-group authorization, ontology-wide biological relation extraction and hosted service operation. |

### 7. Experimental results

At cutoff three on **20 answerable test questions**, macro recall was **0.675** for BM25, **0.675** with graph expansion, **0.825** for accession-aware BM25, **0.625** for MiniLM alone, **0.792** for rank fusion and **0.892** for accession-aware fusion. The last method had precision 0.433 and reciprocal rank 0.933. Four additional test questions were deliberately unsupported. No method returned an empty set on any of them. The answerable-query hit rate of 1.000 for routed fusion means each query recovered at least one relevant passage. [Measured comparisons and intervals](RETRIEVAL.md) · [Per-question data](results.json)

### 8. Ablations and failures

Dense retrieval sometimes ranks semantically similar entries above the named accession. Graph expansion can displace a second required method record (Q14) and can surface a useful entry summary (Q29). Routed fusion still misses some required evidence bundles at cutoff three. A live, separate execution of PEAT's existing `literature_lookup` task on “MolProbity” found three current publication references. The same text in the local index returned three sections of the MolProbity paper. That run used different source populations and has no common relevance denominator. It exercises the existing search and abstract preprocessing task, outside the chat harness. [Live comparison receipt](literature-comparison.json)

### 9. Cross-campaign knowledge

The experiment held source identity and content digest constant for the reuse case, then changed the entry, changed the digest and introduced a conflicting receipt in separate controls. The five prespecified outcomes were inspect / reuse / inspect / inspect / refer to reviewer. A second principal received HTTP 404 for the first owner's receipt. A proposed rule and a contested revision remain separately addressable. The result establishes durable information availability and the behavior of a hand-written review rule. No lab time savings, biological effects or learned policy were measured. [Machine-readable trace](demo/campaign.json)

### 10. Autonomous update service

An approved event becomes a durable job. A local worker can claim, retry, cancel eligible jobs, or record terminal failure. Evidence effects are idempotent across worker and service restarts. A batch has count and time budgets and the time check occurs between jobs. Hour-slot deduplication supports an explicitly invoked schedule. No continuous scheduler was installed. [Operations, CLI and recovery](JOBS.md)

### 11. PEAT integration

The normal authenticated `POST /api/chat` path handles `/index-artifact` and `/evidence` through LangGraph and `Deps`. A local test logs in as two users and opens multiple actual PEAT sessions. It verifies later-session access to the same owner's receipt, second-owner isolation and refusal to index another session's artifact. External scientific tools were stubbed by the fixture, and the path calls no LLM or HPC workflow. A separate demonstration launches real local HTTP and worker processes. The neural comparator runs in the benchmark harness. [Configuration and boundaries](ARCHITECTURE.md)

### 12. Security and reliability

Authorization precedes indexing, lookup and dense encoding. Records and relationship endpoints must share an owner. Search excerpts are bounded and the viewer escapes displayed source content. Queue state changes are fenced by leases; exception classifications omit payloads. A dedicated database check rejects an unrelated SQLite database before changing its contents or journal settings. A regression test hashes the protected file before and after attempted opens. Operational gaps include secret provisioning, retention, transport-level quotas, backup/recovery exercises and recursive dispute propagation. [Independent review](INDEPENDENT_REVIEW.md)

### 13. Performance

The retained CPU run took 1.79 seconds to initialize the encoder and 7.45 seconds to encode the initial 36 records. Mean test query times were 1.55 ms for BM25 and 125.31 ms for routed fusion on this host. Fixed method order and concurrent activity confound those timings. On 5,000 generated metadata records, direct ingestion took 6.22 s. Enqueue plus worker processing took 158.71 s. In the direct database, the median warm query was 0.35 ms for an exact token and 37.51 ms for common terms. These single-writer runs give a concrete cost for recording delivery state. Production throughput and cold latency still require measurement. [Neural experiment](RETRIEVAL.md) · [Storage measurements](storage-profile.json)

### 14. Test results

The Linux default application suite passed **476 tests**, with **4 skipped** and **12 deselected**, in 80.37 seconds. The isolated Windows research environment passed **10 retrieval tests**, including actual pinned ONNX inference and snapshot integrity. These suites overlap. The original 30 Wisdom checks passed before development. The interactive viewer was also exercised in headless Chromium: 40 records, a search filter, a citation that reveals a filtered record, and its original-source link. See the ledger for commands and platform-specific failures. [Execution ledger](LEDGER.md)

### 15. Demonstration

From the repository root in an activated PEAT environment, set `PYTHONPATH=backend` and run `python scripts/wisdom_phase2_demo.py --out .tmp/reproduce`. Open its `campaign.html`. The worker and restarted HTTP listener use a temporary local database. The signed-in PEAT integration test and full benchmark can be run separately.

### 16. Deliverables

| Requested artifact | File |
|---|---|
| A–D. Protocol, literature, corpus and representation | [PROTOCOL.md](PROTOCOL.md), [RESEARCH.md](RESEARCH.md), [CORPUS.md](CORPUS.md), [ARCHITECTURE.md](ARCHITECTURE.md) |
| E. Working software and tests | [Wisdom core](../../../backend/designagent/wisdom), [acquisition](../../../scripts/wisdom_acquire.py), [PEAT integration test](../../../tests/test_auth.py) |
| F–G. Benchmark and results | [Frozen labels](questions.json), [comparison runner](../../../scripts/wisdom_phase2_evaluate.py), [results](results.json), [method and failure analysis](RETRIEVAL.md) |
| H–I. Independent service and integration | [JOBS.md](JOBS.md), [ARCHITECTURE.md](ARCHITECTURE.md) |
| J–L. Demo, validation and diagrams | [Demo runner](../../../scripts/wisdom_phase2_demo.py), [LEDGER.md](LEDGER.md), [independent review](INDEPENDENT_REVIEW.md), [ten diagrams](ARCHITECTURE.md) |

### 17. Git status

`KhareLab/PEAT` is the canonical repository and review destination. `RaghulKS/KhareLab-PEAT` supplies the PR heads. Both repositories carry the same named feature branches. The benchmark used prototype revision `79245683fa2e41259346be38bed51d085c8b81ac`, built on upstream `9deec6d5e59b917eb838e0941aa9a74e572e1490`.

| Change | Fork head and corresponding official branch | Official PR base |
|---|---|---|
| [HPC integration, #17](https://github.com/KhareLab/PEAT/pull/17) | `feat/peat-v2-agent-hpc-integration` | `main` |
| [Wisdom prototype, #18](https://github.com/KhareLab/PEAT/pull/18) | `feat/wisdom-engine-prototype` | `main` |
| [Wisdom scientific validation, #19](https://github.com/KhareLab/PEAT/pull/19) | `feat/wisdom-engine-scientific-validation` | `feat/wisdom-engine-prototype` |

Review #18 before #19. After #18 lands, confirm #19 targets `main` and inspect its remaining diff. The HPC integration has an independent review **#17**.

### 18. Prior engineering obligations

Separate HPC PR #17 was open and assigned to Mason with no review or discussion feedback at inspection. The configured SSH trust stores had no verified Linode host key. The server was not contacted or modified. [Verification record](ENGINEERING_FOLLOWUP.md) · [HPC PR #17](https://github.com/KhareLab/PEAT/pull/17)

### 19. Blockers and incomplete work

Independent judgments, rights-cleared historical campaign records and researcher-defined decision criteria are required for scientific validation. Corpus coverage is restricted to archive annotations and six paragraphs. Online acquisition can time out. Neural ranking has no abstention calibration. Multi-agent role authorization, fine-grained retention, real lab decisions, deployment and external integration with AuCam remain open. The present demo can run offline in their absence.

### 21. Publication and research potential

The most defensible research question is whether accumulating attributable evidence improves a later information decision when comparable and conflicting conditions both occur. The next study needs independently adjudicated answers, document-family holdouts, realistic negatives and replicated campaigns with predeclared outcomes. [Preliminary outline](RESEARCH.md)

### 22. Resume

Verify the snapshot, replay the offline benchmark and rerun the cross-process demo with the ledger commands. Preserve the existing results as v1. Collect independent reviews in a copy of the template and preregister a new evaluation before changing thresholds or labels. [Execution ledger](LEDGER.md)
