# Wisdom Engine: literature findings and research questions

Research date: 2026-11-30. This is a focused architectural review, not a systematic review or a reproduction of any paper's experiments. Statements marked **PEAT inference** are design judgments, not conclusions tested by the cited authors.

## Recommended papers

### Mitchener et al. — Kosmos: An AI Scientist for Autonomous Discovery

[arXiv:2511.02824v1, November 2025](https://arxiv.org/abs/2511.02824v1); [full HTML](https://arxiv.org/html/2511.02824v1), [PDF](https://arxiv.org/pdf/2511.02824).

**Access:** Full primary manuscript available. Inspected introduction, Figure 1 caption, architecture section 2.1, and discussion/limitations 3.1–3.2. PDF screenshot calls returned references without usable image pixels; the Figure 1 visual layout was therefore not independently verified. Its caption explicitly describes dataset/objective → world model coordinating literature/data-analysis agents → scientific reports.

Kosmos updates a structured world model with task-output summaries, then queries it to select the next cycle's tasks. Reports link statements and figures to publications or analysis notebooks. The useful abstraction is shared, persistent, source-linked research state, rather than copying every artifact into every agent's context.

The authors' expert evaluation covered 102 statements from three reports: 79.4% overall accuracy and 57.9% for synthesis statements. These are reported Kosmos results, not PEAT measurements. The limitations acknowledge that traceable provenance does not establish accuracy, novelty, or scientific importance.

**PEAT inference:** Preserve raw evidence and artifact references separately from derived interpretations; make source retrieval independently callable. Transfer the iterative update/query pattern, without copying Kosmos's scale or assuming that its private world-model implementation supplies a reusable schema. A small persistent service is a useful hypothesis about architecture, not a demonstrated autonomous scientist.

### Mohamed, Nováček and Nounu — Discovering protein drug targets using knowledge graph embeddings

*Bioinformatics* 36(2), 603–610 (2020), online August 2019. [DOI](https://doi.org/10.1093/bioinformatics/btz600); [institution-hosted manuscript](https://www.insight-centre.org/wp-content/uploads/2020/05/main_dti.pdf); [Bristol accepted manuscript](https://research-information.bris.ac.uk/ws/files/211156224/paper_30.09.2019.pdf).

**Access:** Publisher DOI route failed. Full institutional manuscripts were accessible; inspected graph representation, supporting datasets, TriModel scoring/training, evaluation protocol, and validation discussion. Bristol labels its copy an accepted manuscript; the Insight copy retains production placeholders.

The paper casts drug–target association discovery as typed link prediction. Supporting graphs integrate entities and relations from biomedical databases including KEGG, DrugBank, UniProt and InterPro. TriModel learns three vector components per entity/relation; its scoring combines symmetric and asymmetric interactions. This differs from embedding passages for semantic retrieval.

The evaluation treats unrecorded drug–target pairs as negatives. **PEAT inference:** Missing knowledge is not equivalent to biological falsity; rankings require contextual interpretation and validation. Database/version drift and entity identity also affect reproducibility. The study's predictive task does not establish passage retrieval quality or transfer to protein-design decisions.

**PEAT inference:** Reuse typed entities, directed relationships and stable identifiers now. Every relationship should retain evidence and context; inferred links must remain predictions. Defer learned link prediction until enough curated data and appropriate held-out evaluation exist. A graph can organize evidence without training a graph embedding model.

### Ian Foster — Agency as a New Organizing Abstraction for Computer Science

[Requested DOI: 10.1145/3806060](https://doi.org/10.1145/3806060); [author preprint arXiv:2610.17410v1, October 2026](https://arxiv.org/abs/2610.17410v1); [full HTML](https://arxiv.org/html/2610.17410v1).

**Access:** DOI endpoint was unavailable and attempted CACM page returned 403. Full author preprint was accessible; inspected abstract, organizing-abstraction discussion, execution/interfaces dimensions and persistence section 5.6. This review does not claim the preprint is textually identical to the publisher version.

Foster frames agency around persistent pursuit of goals with bounded resources, and examines execution, interfaces, correctness, oversight, coordination and persistence. Memory matters because retained information changes later decisions and commitments. Section 5.6 identifies provenance, belief revision, forgetting and continuity as open systems problems.

**PEAT inference:** Give the Wisdom Engine an explicit state owner, lifetime and API independent of individual chats. Treat incoming source text as data, with provenance and authorization, rather than as commands. Keep update work bounded and observable, and preserve contradictory observations rather than silently replacing them.

An independently callable evidence service alone does not satisfy the paper's stronger notion of agency: autonomous goal pursuit, policy generation and accountable action remain additional capabilities to investigate. A deterministic update hook is an architectural seam, not evidence that these capabilities exist.

## Selected related approaches

The [technology matrix](technology-decisions.md) evaluates Microsoft GraphRAG, LightRAG, Graphiti, SQLite FTS5 and W3C PROV. Framework descriptions and licenses were checked against primary repositories or standards, not comparison blogs. None was installed or benchmarked for this review.

The relevant distinction is between three operations: retrieving existing evidence; traversing explicit relationships among evidence and entities; and predicting previously unobserved relationships. Improving one does not establish the quality of the others.

## Research direction

1. **When does explicit relationship expansion help?** Compare lexical retrieval, lexical plus curated aliases, and lexical plus evidence-backed relationship expansion on identical passages and frozen queries. Separate synonym benefits from graph benefits through ablation. Include queries for which expansion introduces irrelevant neighbors.
2. **Does persistent accumulation improve later information decisions?** Deliver a labeled observation in campaign A; restart the service; query from campaign B. Measure newly retrievable evidence and a prespecified, modest information decision. Do not equate a scripted choice with biological improvement.
3. **Can provenance survive interpretation and revision?** Trace a derived statement to exact passages, versions and analysis artifacts. Audit whether those passages actually support the claim; citation existence is a separate metric. Present conflicting conditions side by side and measure whether retrieval preserves them.
4. **What transfers beyond a toy corpus?** Create a rights-cleared, domain-relevant full-text corpus with expert-reviewed labels, protein/species/condition normalization, cross-paper contradictions and campaign-held-out questions. Add dense/hybrid retrieval only as an evaluated comparator.

Publication potential is an open question. Credible research would require stronger datasets, independent annotation, repeated campaigns, error analysis, resource accounting and comparison with established retrieval/memory systems. This review makes no novelty claim.

## Access and interpretation limits

- No full article text or paper figures are bundled in the repository. External links identify the inspected sources.
- Figure 1's caption and associated architecture text were inspected; visual inspection remains incomplete.
- Publisher access failed for Mohamed and Foster; institutional/author manuscripts were used instead.
- Licenses apply to the named software projects; source articles, datasets, model weights and hosted APIs can have separate terms.
- This review supplies architecture hypotheses. It does not demonstrate the prototype's features, retrieval gains, scientific validity, or production readiness.
