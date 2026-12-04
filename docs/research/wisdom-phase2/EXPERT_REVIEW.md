# Source and relevance adjudication package

**Status: prepared, not independently reviewed.** No researcher or domain expert has yet approved these labels. The assistant-authored labels were frozen before retrieval scoring; this package provides a route to improve them without rewriting the original results.

## Review sequence

1. Run `python scripts/wisdom_acquire.py` and record the hashes from `freeze.json`.
2. Inspect `CORPUS.md` for the deliberately bounded inclusion policy and source rights.
3. For each literature record in `corpus.json`, follow its article URL, DOI and section; compare the quoted text with the primary source. `context.paragraph_index` and `paragraph_sha256` identify the selector and extracted text. Confirm that the passage's rights declaration applies and that attribution is complete.
4. For each PDB entry, compare the normalized metadata with the RCSB entry response. Distinguish entry identifiers, publication DOIs, PubMed identifiers, methods, model counts, resolution and version history. Missing resolution is not a zero value.
5. Review each question without looking at retrieval rankings. Mark every passage that supplies a required fact, a reasonable alternative supporting passage, and a tempting but inadequate passage. For multi-part questions, state the minimum complete evidence bundle.
6. Resolve disagreements and create a new version of corpus/labels with a new freeze timestamp. Preserve the current snapshot and reported results. Repeat scoring against the new version and show both versions' results.

`review-template.json` provides one blank adjudication record per query and embeds the frozen source IDs/labels. All decisions are initially `pending`. Reviewer identities and notes should be filled only by the person who actually performs the review. This is a preparation artifact, not evidence of human annotation.

## Questions needing particular judgment

- **Q22:** Three selected MolProbity paragraphs explicitly mention resolution-matched comparisons. Check whether each supplies enough detail for the question, rather than rewarding mere terminology overlap.
- **Q23:** The passage establishes what a geometry quality score measures; the statement that this does not directly measure protein activity is a scope inference. Decide whether to keep this as an interpretation/qualification task or move it outside factual evidence-retrieval scoring. No activity validation is claimed.
- **Q27:** The archive article describes weekly annotation updates at publication time. Check that an answer preserves that time context and does not assert the current live update schedule.
- **Q28–Q30:** Multi-record questions ask for explicit metadata connections. `REFERENCES` edges connect sections of the same entry. They are not experimentally established biological relations, and measuring their benefit does not establish biological graph reasoning.
- **Q33–Q36:** Empty relevance labels mean the bounded corpus cannot establish an answer. Similar vocabulary in a passage is not positive support. Decide whether correct behavior is full abstention, qualified explanation of missing information, or a factual partial answer.

## Per-source checks

| Source family | Review concern |
| --- | --- |
| Ubiquitin: 1UBQ, 1D3Z | Crystal versus solution-NMR methods; NMR ensemble count; no inference from geometric metadata to biochemical function. |
| Fluorescent proteins: 1EMA, 1GFL, 2Y0G, 2H5Q | Distinct archive entries can have similar titles and equal resolutions. Identify the correct entry before comparing measurements. No imaging performance comparison follows from metadata alone. |
| MolProbity, Chen et al. | Geometric quality statistics, local/global distinction and resolution-dependent comparisons; definitions are article-time descriptions. |
| RCSB archive, Burley et al. | Stable accession versus entry version, external annotation provenance, computed versus experimental structures, and search attributes. |

## Threats to validity to retain after review

This is a convenience corpus with only eight independent source documents. Records from one PDB entry are correlated, question splits share the document corpus, and several questions are deliberately answerable through exact identifiers. Expert review can improve label validity; it cannot by itself establish generalization, scientific decision benefit or publication novelty. A later study needs larger independently selected corpora, document/campaign-held-out splits and blind domain-expert adjudication.
