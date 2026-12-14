# Evidence, retrieval and independent scientific memory

## What the literature contributes

Mitchener and colleagues' Kosmos uses a shared world model to coordinate literature and analysis agents. The transferable idea for PEAT is a source-addressable record that outlives a turn. Here, two processes read the same persisted receipt under an authorized identity. Kosmos evaluates scientific statements at a different scale. Its results do not measure the accuracy of this implementation. [Kosmos manuscript](https://arxiv.org/abs/2511.02824)

Mohamed, Nováček and Nounu train embeddings for typed knowledge-graph link prediction. This motivates representing predicate, direction and supporting record explicitly. Their prediction target differs from ranking source passages. The current corpus supplies 24 known section-membership links and no independently labeled missing biological links to predict. The prior review inspected accepted manuscripts. Direct publisher access was unavailable in this check. [Author manuscript](https://research-information.bris.ac.uk/ws/files/211156224/paper_30.09.2019.pdf) · [Article DOI](https://doi.org/10.1093/bioinformatics/btz600)

Foster frames agency in terms of goal pursuit under bounded resources, including persistence and oversight. Here a worker has one permitted operation, a lease, an attempt limit and an inspectable disposition. A source and a derived interpretation remain individually addressable after revision. The tested scope ends at processing approved evidence events. [Author preprint](https://arxiv.org/abs/2610.17410)

Sentence-BERT motivates independent encoding of passages and questions. BEIR motivates comparison across retrieval systems and datasets, including a strong lexical baseline. The study used a smaller pinned sentence transformer with local CPU inference and a single fixed corpus. Reciprocal rank fusion combines ordinal rankings without a fitted scale for BM25 and cosine scores. Exact entity identifiers have a separate experimental control. [Sentence-BERT](https://aclanthology.org/D19-1410/) · [BEIR](https://arxiv.org/abs/2104.08663) · [Original RRF paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)

ALCE evaluates generated answers and citations. This work checks a narrower property: a selected claim resolves to a specific text span or metadata field. It separately records missing fields and explicit disagreements. W3C PROV provides useful distinctions between entities, activities and attributed derivations. The current schema uses a subset of these concepts and has no PROV interchange validation. [ALCE](https://aclanthology.org/2023.emnlp-main.398/) · [PROV-DM](https://www.w3.org/TR/prov-dm/)

## Technology decisions

| Decision | Why here | What would warrant changing it |
|---|---|---|
| Retain SQLite FTS5, WAL and explicit relationship rows | Owner-local ranking, receipts and citations can be inspected offline. The existing project already operates embedded databases. | Concurrent remote writers, high tenant counts, measurable long-tail latency, or operational backup requirements that exceed a single host. [FTS5 documentation](https://www.sqlite.org/fts5.html) |
| Use exact identifiers and a local ONNX encoder as comparators | No hosted inference billing or forwarding private text. Lock the model and verify the bytes. Exact routing has a separate lexical-only baseline. | Expert-reviewed paraphrases, larger document families or multilingual inputs show a domain encoder or reranker adds value. [Pinned model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) |
| Keep the existing PEAT lake authoritative for its artifacts | The bridge copies a selected catalogue receipt. The independent service can restart without taking a Kuzu writer lock. | Agreed event schema, authorized provenance feed and successful replay, rollback, and cross-user tests on actual campaign metadata. |
| Evaluate graph frameworks after a stronger graph benchmark | Simple record links had no net recall gain. GraphRAG's corpus graph, LightRAG's graph retrieval and Graphiti's evolving episodes address richer workloads. We reviewed the designs without running a head-to-head framework benchmark. | New source families contain qualified relations and temporal changes, and expert judgments can measure mistakes in both retrieval and updates. [GraphRAG](https://github.com/microsoft/graphrag) · [LightRAG](https://github.com/HKUDS/LightRAG) · [Graphiti](https://github.com/getzep/graphiti) |
| Keep generation extractive during validation | A source-field claim is reproducible without an LLM key. Unsupported open-ended retrieval already fails on four controls. | Independent support labels, adversarial unsupported cases and explicit controls for generation and citation precision. |

The original review records source-access limitations, publication versions, alternative systems and design motivations. This phase adds implemented comparisons and recovery evidence. [Phase I literature review](../wisdom-engine/literature-review.md) · [Technology comparison](../wisdom-engine/technology-decisions.md)

## Preliminary manuscript outline

| Section | Evidence available for a draft | Open work before stronger claims |
|---|---|---|
| Abstract and motivation | Reusable evidence outside a PEAT conversation, grounded in a small structural archive task. | Establish researcher demand for a precisely defined repeated task. |
| Related work | Source-linked memory, bounded agency, graph semantics, lexical and neural retrieval. | Systematic comparison with graph and temporal memory systems on identical inputs. |
| System and representation | Scope-bound identifiers, explicit revisions, immutable passages, durable delivery, optional chat commands. | Authenticated service-to-service sharing and revocation with operational audit. |
| Methods and results | Frozen questions, six methods, ablations, per-question ranks, unsupported controls, local replay and failure examples. | Recruit independent raters, adjudicate disagreements and freeze a new document/family-held-out set. |
| Knowledge transfer | A real restarted local service, public source records and simulated review receipts. | Repeat in independent authorized campaigns, with a prespecified baseline, researcher time and decision-error outcomes. |
| Discussion and limitations | Exact identifiers explain much of the retrieval gain. Retrieval alone failed to abstain. | Evaluate semantic support and scientifically meaningful corrections independently of successful citation lookup. |

These measurements support a reproducible software and retrieval study. Novelty, biological efficacy and improvement in researcher decisions remain unestablished.
