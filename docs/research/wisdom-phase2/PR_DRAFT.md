# Experimental Wisdom service for source-linked archive review

The published review is [KhareLab/PEAT #19](https://github.com/KhareLab/PEAT/pull/19), stacked on [the prototype in #18](https://github.com/KhareLab/PEAT/pull/18). The text below records the original proposal.

## Motivation and scope

A PEAT session can retrieve results and create artifacts. The open architectural question is how a later authorized session can recover the evidence for an earlier conclusion, including a later challenge. This branch implements a bounded metadata-review experiment and a query-level retrieval study. A standalone HTTP adapter and an opt-in PEAT chat bridge share an evidence core with owner-scoped data. The development branch extends the Phase I prototype. The review target and deployment decision are open.

## Changes

- Acquire and verify a public corpus from six PDB entries and two archive/validation articles. Preserve passage locators, rights, versions, and acquisition failures. Freeze 36 queries and their relevance judgments.
- Compare six configurations across BM25, explicit links, identifier routing, ONNX MiniLM and reciprocal rank fusion. Retain public-vector replay, full per-query results and integrity manifests.
- Persist approved update jobs with bounded retries, leases, per-owner limits, audit history and an independent worker. Surface missing metadata, visible conflicts and citations in structured extractive answers.
- Introduce environment-only `DESIGNAGENT_WISDOM_DB` and the signed-in commands `/index-artifact` and `/evidence`. The original coordinator continues to handle ordinary requests. Existing PEAT stores remain authoritative.

## Evidence for review

The controlled experiment gives BM25 recall@3 of 0.675 and accession-aware fusion 0.892 on 20 answerable test questions. Four unsupported questions elicited candidates from every ranker. In the public-source demo a new process recovered a simulated receipt; a contrary receipt changed the prescribed action to human review. The paper and entry families overlap across query splits. A lab expert has yet to validate the judgments or usefulness of the decision rule.

The Linux default PEAT suite passed 476 tests with four skips and twelve deselections. The isolated neural environment separately passed ten retrieval tests. The GUI artifact's catalogue, filter, citation navigation and source link were exercised with headless Chromium. The full PEAT frontend, hosted service, LLM and HPC were outside this test run.

## Security and compatibility

Session ownership is resolved from PEAT's authenticated context before indexing. Public demo vectors are bound to the frozen source hashes. A job may write approved evidence locally; it cannot execute shell commands or fetch a supplied URL. The direct API form and existing Phase I test suite continue to work. Sensitive multi-tenant deployments still require appropriate authorization, storage protection, revocation, retention and resource controls.

## Reproduce and review

Start with the [execution ledger](LEDGER.md). Review the distinction between a source and an interpretation in [the data model](ARCHITECTURE.md), inspect the unsupported-query outputs in [the results](RETRIEVAL.md), then record any disputed label in a copy of the [expert template](review-template.json). Is the artifact-receipt seam appropriate? Which authorized source should represent the first real campaign? What should prevent reuse of an out-of-date or contested result?
