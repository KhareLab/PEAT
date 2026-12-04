"""Owner isolation and deterministic ranking checks; no network in these tests."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from designagent.wisdom import Engine, Evidence
from designagent.wisdom.retrieval import (
    MiniLMEncoder,
    Retriever,
    SnapshotEncoder,
    accessions,
    model_manifest,
    prepare_model,
    reciprocal_rank_fusion,
    sha256,
)


class FixtureEncoder:
    def __init__(self):
        self.seen = []

    def encode(self, texts):
        self.seen.extend(texts)
        vectors = []
        for text in texts:
            values = np.asarray(
                ["alpha" in text.lower(), "beta" in text.lower(), True], dtype=np.float32
            )
            vectors.append(values / np.linalg.norm(values))
        return np.asarray(vectors, dtype=np.float32).reshape((-1, 3))


def evidence(source, text, entities=()):
    return Evidence(
        source_id=source,
        title="Original software fixture",
        text=text,
        kind="annotation",
        entities=entities,
    )


def test_owner_filtering_precedes_encoding_and_ranking(tmp_path):
    path = tmp_path / "scope.sqlite3"
    with Engine(path, "alice") as alice, Engine(path, "bob") as bob:
        public = alice.ingest_evidence(evidence("a", "alpha public"))
        secret = bob.ingest_evidence(evidence("b", "alpha secretmarker"))
        encoder = FixtureEncoder()
        retriever = Retriever(alice, [public, secret], encoder)
        assert not any("secretmarker" in text for text in encoder.seen)
        for mode in ("dense", "hybrid_rrf", "hybrid_exact", "lexical", "lexical_graph"):
            assert [row["evidence_id"] for row in retriever.query("alpha", mode)] == [
                public["evidence_id"]
            ]
        before = retriever.query("alpha", "hybrid_rrf")
        for index in range(10):
            bob.ingest_evidence(evidence(f"private-{index}", "alpha beta " * (index + 1)))
        assert retriever.query("alpha", "hybrid_rrf") == before


def test_constructor_resolves_authoritative_metadata(tmp_path):
    with Engine(tmp_path / "metadata.sqlite3", "alice") as engine:
        row = engine.ingest_evidence(evidence("a", "alpha actual"))
        altered = {**row, "text": "beta spoofed", "owner": "bob"}
        retriever = Retriever(engine, [altered], FixtureEncoder())
        assert retriever.query("alpha", "dense")[0]["text"] == "alpha actual"


def test_exact_route_uses_metadata_aliases_and_keeps_base_fallback(tmp_path):
    with Engine(tmp_path / "ids.sqlite3", "alice") as engine:
        a = engine.ingest_evidence(evidence("PDB:1UBQ:summary", "alpha archive", ("1UBQ",)))
        b = engine.ingest_evidence(evidence("PDB:1EMA:summary", "beta archive", ("1EMA",)))
        retriever = Retriever(engine, [a, b], FixtureEncoder())
        for mode in ("lexical_exact", "hybrid_exact"):
            found = retriever.query("PDB1ubq", mode)
            assert [row["evidence_id"] for row in found] == [a["evidence_id"]]
        assert retriever.query("alpha", "hybrid_exact") == [
            {**row, "retrieval_mode": "hybrid_exact"}
            for row in retriever.query("alpha", "hybrid_rrf")
        ]


def test_accession_normalization_does_not_treat_a_year_as_identifier():
    assert accessions("pdb:1ubq PDB1EMA PMC:12345") == {"PDB:1UBQ", "PDB:1EMA", "PMC12345"}
    assert accessions("published in 2024") == set()
    assert accessions("PDB:1234") == {"PDB:1234"}


def test_rrf_deduplicates_per_ranker_and_breaks_ties_stably():
    scores = reciprocal_rank_fusion([["b", "a", "a"], ["a", "b"]])
    assert [source for source, _ in scores] == ["a", "b"]
    assert scores[0][1] == scores[1][1] == 1 / 61 + 1 / 62


def test_invalid_inputs_and_empty_snapshot(tmp_path):
    with Engine(tmp_path / "empty.sqlite3", "alice") as engine:
        retriever = Retriever(engine, [], FixtureEncoder())
        assert retriever.query("alpha", "dense") == []
        assert retriever.query("", "dense") == []
        with pytest.raises(ValueError, match="mode"):
            retriever.query("alpha", "unknown")
        with pytest.raises(ValueError, match="top_k"):
            retriever.query("alpha", top_k=True)


def test_tampered_local_model_fails_before_download(tmp_path):
    path = tmp_path / "onnx" / "model.onnx"
    path.parent.mkdir()
    path.write_bytes(b"corrupted local model")
    with pytest.raises(ValueError, match="integrity"):
        prepare_model(tmp_path)


def test_actual_pinned_onnx_is_deterministic_and_normalized():
    pytest.importorskip("onnxruntime", reason="install the Phase II neural research extra")
    pytest.importorskip("tokenizers", reason="install the Phase II neural research extra")
    path = Path(__file__).resolve().parents[1] / ".tmp/models/all-MiniLM-L6-v2"
    if not (path / "onnx/model.onnx").exists():
        pytest.skip("explicitly provision pinned model first; tests never download weights")
    encoder = MiniLMEncoder(path)
    vectors = encoder.encode(["Public structural archive metadata."] * 2)
    assert vectors.shape == (2, 384)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    assert np.array_equal(vectors[0], vectors[1])


def test_public_snapshot_replay_rejects_unknown_text_and_tampering(tmp_path):
    vector = np.zeros((1, 384), dtype=np.float32)
    vector[0, 0] = 1
    path = tmp_path / "embedding_snapshot.npz"
    np.savez_compressed(path, documents=vector, queries=vector)
    text_hash = hashlib.sha256(b"public fixture").hexdigest()
    manifest = {
        "model": model_manifest(),
        "npz_sha256": sha256(path),
        "document_text_sha256": [text_hash],
        "query_text_sha256": [text_hash],
    }
    (tmp_path / "embedding_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    encoder = SnapshotEncoder(tmp_path)
    assert np.array_equal(encoder.encode(["public fixture"]), vector)
    with pytest.raises(ValueError, match="absent"):
        encoder.encode(["private unknown fixture"])
    path.write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="integrity"):
        SnapshotEncoder(tmp_path)


def test_metrics_use_cutoff_and_negative_queries_do_not_invent_recall():
    from scripts.wisdom_phase2_evaluate import metrics

    assert metrics(["wrong", "relevant"], ["relevant"], 1)["recall"] == 0
    result = metrics(["wrong", "relevant"], ["relevant"], 3)
    assert result["recall"] == 1
    assert result["precision"] == 1 / 3
    assert result["reciprocal_rank"] == 1 / 2
    assert metrics([], [], 3)["recall"] is None
    assert metrics([], [], 3)["abstained"] is True
