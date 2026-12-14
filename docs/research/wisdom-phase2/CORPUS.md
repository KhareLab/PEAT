# Bounded scientific corpus and frozen questions

The offline snapshot contains **36 records from eight source documents**, not 36 independent studies: six public PDB entry metadata responses rendered into five short records each, plus six selected paragraphs from two open-access archive/validation articles. It contains no sequences, coordinates, engineering protocols, pathogenic targets or activity measurements.

`corpus.json` is an array of Phase I `Evidence` arguments. `questions.json` contains 36 assistant-authored, source-inspected questions (12 development, 24 test), including four unsupported questions. `relationships.json` supplies 24 explicitly curated `REFERENCES` links between metadata sections and their own entry summary. Endpoints are source IDs; the evaluator resolves these to stored evidence IDs. An edge's supporting evidence is the originating metadata section. These links encode record membership, not a biological mechanism, causation or predicted interaction.

## Inclusion and exclusions

PDB accessions were fixed before acquisition: **1UBQ and 1D3Z** (ubiquitin); **1EMA, 1GFL and 2Y0G** (green fluorescent proteins); **2H5Q** (mCherry). Selection deliberately contrasts X-ray and solution-NMR archive metadata. The normalizer verifies accession and benign title, then reads only title, method, resolution, deposited model/entity counts, publication identifiers and revision history. The script never requests sequence or coordinate endpoints. Missing NMR resolution is rendered as not reported, not as zero.

Article paragraphs were manually selected and inspected before retrieval scoring. Selectors use zero-based `body//p` document order; the exact selected text, nearest section heading, paragraph hash, title, DOI and author names are retained. The paragraphs concern score definitions, comparative quality, annotation provenance, archive versioning and search attributes. They do not instruct users to alter a protein or execute an experiment.

| Source | Included paragraph indices | Rights / attribution |
| --- | --- | --- |
| [Chen et al., MolProbity: all-atom structure validation for macromolecular crystallography](https://europepmc.org/articles/PMC2803126), DOI [10.1107/S0907444909042073](https://doi.org/10.1107/S0907444909042073) | 11, 23, 36 | Article XML explicitly permits unrestricted reproduction under the Creative Commons Attribution Licence. The XML does not state a version, so none is invented. Full author attribution and declaration are in each record and acquisition manifest. |
| [Burley et al., RCSB Protein Data Bank (RCSB.org): delivery of experimentally-determined PDB structures alongside one million computed structure models of proteins from artificial intelligence/machine learning](https://europepmc.org/articles/PMC9825554), DOI [10.1093/nar/gkac1077](https://doi.org/10.1093/nar/gkac1077) | 25, 36, 56 | CC BY 4.0, explicitly linked within the article's license declaration. Full author list, title, DOI, source link and unmodified selected text are retained. |
| [wwPDB archive metadata](https://www.wwpdb.org/about/usage-policies) via [RCSB Data API](https://data.rcsb.org/) | Five deterministic metadata renderings per entry | Archive data are CC0 1.0; primary publication DOI, PubMed identifier and entry accession preserve attribution routes. Metadata renderings are original deterministic summaries rather than quotations from the original structure papers. |

No full paper is bundled. Creative Commons article notices apply to the six selected paragraphs. Text is whitespace-normalized, with citation markers retained; it has not been rewritten to improve retrieval. Fields may reflect the capture date and are not promises about the archive today.

## Acquisition and reproducibility

From the repository root, offline integrity verification is:

```powershell
python scripts/wisdom_acquire.py
```

Fresh acquisition is explicit and refuses to overwrite a frozen snapshot:

```powershell
python scripts/wisdom_acquire.py --acquire --output "$env:TEMP\peat-wisdom-corpus-refresh"
```

Use a fresh output directory. The command downloads only the fixed eight sources, applies the same field/paragraph selectors and rights checks, and records successes/failures before writing a complete corpus. No credential, live LLM, production service or private data is required. `--cache` can reuse XML already fetched by this acquisition workflow; it is optional and the source transport is recorded. The committed snapshot is self-contained and does not depend on that temporary cache.

`acquisition-attempts.json` records included source URLs, response SHA-256 values, transport, rights and normalized record counts. The PMC records in this run reused XML fetched during the same mission after the first endpoint form timed out. Their `retrieved_at` denotes manifest recording/cache consumption time, not an independently measured initial HTTP completion time. `acquisition-diagnostics.json` preserves the initial endpoint failures and exclusions. The external providers can change records or paragraph order: a fresh acquisition is a new snapshot requiring renewed source review and question labels. A successful fresh download is not proof its bytes match the old snapshot.

## Frozen evaluation contract

`freeze.json` contains corpus, question and relationship SHA-256 values and the freeze timestamp, established **before retrieval scoring or tuning**. Each question gives a category, relevant source IDs and a rationale. Labels were prepared by the coding assistant from inspected source content; they are neither independent human annotation nor domain-expert adjudication. The same small document corpus appears in both query splits; this is query-held-out evaluation, not document-held-out generalization. The source families are available in `context.family` for grouped reporting.

The corpus text and labels are frozen. Corrections discovered after scoring must be recorded as a new corpus/label version, and any affected comparisons rerun. Do not edit test queries in response to retrieval failures. Owner isolation is assessed with separate synthetic security tests, not by adding private content to this public corpus.

Some questions require several metadata records; recall measures the specified evidence bundle. Paraphrases, source provenance and multiple-entry comparisons extend beyond exact accessions. Missing metadata and unsupported questions require abstention/qualification. A passage about a geometric quality score does not establish wet-lab activity. Historical article descriptions of website updates are article-time claims, not fresh operational guarantees.

Limitations: this compact convenience sample tests retrieval mechanics and scientific-metadata interpretation. Five records from one entry are correlated, graph edges encode explicit record membership, and long article passages may dominate lexical scores. There are no biological contradictory measurements, independent campaigns or scientific outcome labels. Corpus quality and labels need expert review before stronger scientific claims.
