import hashlib
import sqlite3
from contextlib import closing

import pytest
from designagent.wisdom.engine import Engine, Evidence
from designagent.wisdom.grounding import SourceQuestion, answer
from designagent.wisdom.jobs import JobQueue


def test_reject_existing_non_wisdom_database_without_any_write(tmp_path):
    path = tmp_path / "peat.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE scores(id INTEGER PRIMARY KEY)")
    before = hashlib.sha256(path.read_bytes()).digest()
    for constructor in (JobQueue, Engine):
        with pytest.raises(ValueError, match="dedicated Wisdom"):
            constructor(path, "a")
    assert hashlib.sha256(path.read_bytes()).digest() == before


def test_answers_identify_exact_source_fields_and_preserve_disagreement(tmp_path):
    path = tmp_path / "evidence.db"
    with Engine(path, "owner") as engine, Engine(path, "other") as other:
        source = Evidence(source_id="a", kind="annotation", title="Entry", text="First snapshot.")
        a = engine.ingest_evidence(source)["evidence_id"]
        b = engine.ingest_evidence(source.model_copy(update={"text": "Revised."}))["evidence_id"]
        query = SourceQuestion(evidence_ids=[a, a], field="passage")
        (claim,) = answer(engine, query)["claims"]
        assert claim["value"] == source.text and claim["locator"]["end"] == len(source.text)
        assert answer(other, query)["status"] == "insufficient_evidence"
        assert not answer(engine, SourceQuestion(evidence_ids=[a], field="doi"))["claims"]
        edge = {"source_id": b, "target_id": a, "evidence_id": b, "kind": "SUPERSEDES"}
        engine.apply_update("revision", source, [edge])
        assert answer(engine, query)["status"] == "review_required"
        conclusion = engine.ingest_evidence(
            Evidence(
                source_id="reading",
                title="Interpretation",
                kind="interpretation",
                text="Based on the first snapshot.",
                supports=(a,),
            )
        )
        derived = SourceQuestion(evidence_ids=[conclusion["evidence_id"]], field="passage")
        assert answer(engine, derived)["review_edges"][0]["target_id"] == a
        assert answer(engine, SourceQuestion(evidence_ids=[b], field="passage"))["status"] == (
            "source_reported"
        )
