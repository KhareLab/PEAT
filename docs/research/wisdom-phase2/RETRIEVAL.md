# Phase II measured retrieval comparison

The locked run used **actual local neural inference**, not simulated embeddings.
On 20 answerable test questions, RRF with accession routing had recall@3 of
0.892 versus BM25's 0.675. Dense retrieval alone scored 0.625. All methods returned
candidates on all four unsupported questions: **abstention accuracy was zero**.
These are retrieval measurements on a small public metadata corpus, not evidence
of answer correctness, research productivity, or scientific validity.

The protocol was committed as `49f87fe`; the 36 passages, 36 questions and 24
reference edges were frozen in `2279229` before scoring. `freeze.json` and
`results.json` record exact input hashes. `retrieval_design.json` fixes the design;
neither dev nor test labels were used to optimize model, weights, thresholds or
accession routing. The additional lexical/accession ablation was requested and
implemented before the first run. The first completed neural run is retained in
`results.json`; a subsequent offline snapshot replay reproduced every returned
source order and metric in all six modes.

| Method | Dev recall@3 (12) | Test recall@3 (20) | Test precision@3 | Test MRR@3 | Test hit@3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | 0.833 | 0.675 | 0.333 | 0.667 | 0.750 |
| BM25 + one-hop references | 0.833 | 0.675 | 0.333 | 0.667 | 0.750 |
| BM25 + accession route | 1.000 | 0.825 | 0.400 | 0.842 | 0.900 |
| MiniLM dense | 0.750 | 0.625 | 0.300 | 0.658 | 0.750 |
| RRF, k=60 | 0.917 | 0.792 | 0.383 | 0.783 | 0.900 |
| RRF + accession route | 1.000 | 0.892 | 0.433 | 0.933 | 1.000 |

Each answerable query contributes equally. Recall divides retrieved relevant
passages by all labeled relevant passages; precision divides by the cutoff,
including unused slots. MRR uses the first relevant rank at the cutoff. Hit rate
requires at least one relevant passage, so 1.000 hit rate does not mean complete
evidence retrieval. Negatives are excluded from these averages and reported
separately. Citation resolution was 1.000 for all methods: every returned ID
resolved to an owner-visible record. This does not assess whether a record
actually supports an answer. Zero private records appeared in this all-public
benchmark; adversarial owner isolation is tested separately.

The encoder is
[sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41),
Apache-2.0, pinned to revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Its 90,405,214-byte ONNX file has SHA-256
`6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452`.
The tokenizer and auxiliary files also have hard-coded digests. No model weights
are committed. Inference uses ONNX Runtime CPU, one intra/inter-op thread,
sequential execution, 256-token truncation, attention-mask-weighted mean pooling
and L2 normalization. The 384-dimensional vectors and reproducible encoding
recipe follow the model's documented mean-pooling usage. Document input is title,
section, entities and passage text separated by newlines; queries are unchanged.

The API builds a visible snapshot by resolving every candidate ID through the
trusted owner-scoped engine before encoding. The dense index contains only those
records. BM25 uses the existing owner-partitioned FTS5 index. RRF combines the first
50 lexical and first 50 dense results using `1/(60+rank)`, with stable ID tie
breaking. Graph expansion uses the frozen 24 explicit same-entry `REFERENCES`
edges, with stored source attribution; it does not infer biological relationships.
Accession routing normalizes PDB/PMC identifiers from the query and matches
explicit source metadata. When at least one match exists, results are restricted
to matching accessions; otherwise the base method is unchanged. It does not infer
that the named accession exists in the real archive.

## Where it fails and what the gain means

Dense retrieval won on two test queries and lost on five against BM25. It missed
the enhanced-green-fluorescent-protein identity in Q17 and lost one of the two
required entry records in Q14, Q15 and Q31. Unrouted RRF improved four and lost one
test query. Graph references improved Q29's identity/publication lookup but lost
one required method record in Q14: one-hop neighbors can occupy limited result
slots without satisfying the information need.

The accession signal accounts for much of the gain: BM25 plus routing improved
recall by 0.150 over BM25, while routed RRF improved by 0.217. Routed RRF still
retrieved only part of Q19, Q28 and Q30's required evidence at cutoff three. No
method knows when the corpus cannot answer Q33–Q36. Broad lexical matches also
return unrelated records for unsupported questions; this is not solely a dense
retrieval problem. The service must not present a nonempty candidate list as an
answer or as proof that the requested fact exists.

The descriptive paired query bootstrap (5,000 samples, seed 1729) gives recall@3
differences versus BM25 of:

| Method | Mean difference | Descriptive 95% percentile interval | Wins / ties / losses |
| --- | ---: | --- | --- |
| Graph | 0.000 | [-0.075, 0.075] | 1 / 18 / 1 |
| BM25 + accession | 0.150 | [0.000, 0.300] | 3 / 17 / 0 |
| Dense | -0.050 | [-0.225, 0.150] | 2 / 13 / 5 |
| RRF | 0.117 | [-0.025, 0.275] | 4 / 15 / 1 |
| RRF + accession | 0.217 | [0.067, 0.392] | 6 / 14 / 0 |

These intervals describe this fixed query set. They are not independent evidence
of general superiority: labels were source-inspected by assistants, related
questions share records, seven relevant passage IDs occur in both dev and test,
and article/protein families overlap. There is no document-held-out or external
expert-annotated evaluation. The model may have seen public source facts during
pretraining. A future evaluation should freeze independently reviewed labels and
hold out document families; changing this benchmark after inspecting results
would require a new version rather than replacing these measurements.

Recall sensitivity at cutoff 1 / 3 / 5 was BM25 0.442 / 0.675 / 0.767 and routed
RRF 0.683 / 0.892 / 1.000. Full cutoff results and per-query ranks, provenance,
retrieval paths, negative outputs and latency are in `results.json`.

Model startup took 1.79 s and initial document encoding 7.45 s in the retained
run. Mean test query time was BM25 1.55 ms, dense 18.63 ms, RRF 60.02 ms and routed
RRF 125.31 ms. Concurrent work and fixed method order confound these single-run
times; they are not reliable comparative performance estimates. No latency
conclusion or optimization was based on them. Environment/package versions are
recorded with the results.

## Reproduce

Use an existing PEAT Python environment with Pydantic installed, or a dedicated
environment as below. `requirements-wisdom-phase2.txt` keeps heavy retrieval
dependencies separate from normal PEAT operation.

```powershell
uv venv .venv-phase2 --python ..\PEAT-v2\.venv\Scripts\python.exe
uv pip install --python .venv-phase2\Scripts\python.exe -r requirements-wisdom-phase2.txt pydantic==2.12.5 pytest==9.0.2
$env:PYTHONPATH='backend;.'

# Explicit network provisioning; runtime inference never downloads weights.
.venv-phase2\Scripts\python.exe -m designagent.wisdom.retrieval .tmp/models/all-MiniLM-L6-v2

# Actual local ONNX inference; use a fresh output path to preserve retained measurements.
.venv-phase2\Scripts\python.exe scripts/wisdom_phase2_evaluate.py --output .tmp/phase2-rerun

# Reproduce all rankings offline from verified public embeddings; no model install needed.
.venv-phase2\Scripts\python.exe scripts/wisdom_phase2_evaluate.py --snapshot docs/research/wisdom-phase2 --output .tmp/phase2-replay

.venv-phase2\Scripts\python.exe -m pytest --noconftest --basetemp=.tmp/phase2-retrieval-tests tests/test_wisdom_retrieval.py -q
```

The committed NPZ contains only embeddings of this public corpus and its queries.
`embedding_manifest.json` binds it to model, input hashes, source IDs, text hashes
and dimensions. The replay encoder rejects corrupted files and unknown text;
it cannot answer new queries. It must not be used as storage for private-owner
embeddings. The actual encoder and snapshot both serve the same `encode` API.
Rebuild a `Retriever` after ingestion to include new evidence.

Validated: ten retrieval tests, including actual model determinism/unit norms,
owner filtering before encoding, hidden-owner score/order stability, authoritative
metadata reload, accession normalization, RRF tie handling, tamper rejection,
snapshot replay and metric cutoff behavior. The actual-model test skips with an
explicit reason when weights are absent; no test silently downloads them.

![Dev and test recall comparison](retrieval_comparison.png)
