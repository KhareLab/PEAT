"""Local SQLite and Kuzu tests using a synthetic catalogue entry."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from designagent.artifacts.store import ArtifactStore
from designagent.lake.graph import GraphStore
from designagent.wisdom.bridge import evidence_command
from designagent.wisdom.engine import Engine

LINKS = "MATCH (r:EvidenceReceipt)-[:CATALOGUED_IN]->(c:Campaign) RETURN r.id, c.id"


@pytest.fixture
def graph(tmp_path):
    store = GraphStore(tmp_path / "history", buffer_pool_mb=96)
    try:
        yield store
    finally:
        store.close()


def test_missing_campaign_creates_neither_placeholder_nor_orphan(graph):
    graph.upsert_campaign("unrelated", "Other archive", "")
    assert not graph.link_evidence_receipt("ev-test", "absent")
    assert graph.query("MATCH (c:Campaign) RETURN c.id") == [{"c.id": "unrelated"}]
    assert graph.query("MATCH (r:EvidenceReceipt) RETURN r.id") == []


def test_graph_serializes_replays_and_rejects_reassignment(graph):
    graph.upsert_campaign("first", "Archive", "")
    graph.upsert_campaign("other", "Other archive", "")
    with ThreadPoolExecutor(max_workers=4) as pool:
        writes = [pool.submit(graph.link_evidence_receipt, "ev-test", "first") for _ in range(8)]
        assert all(job.result() for job in writes)
    with pytest.raises(RuntimeError):
        graph.link_evidence_receipt("ev-test", "other")
    assert graph.query(LINKS) == [{"r.id": "ev-test", "c.id": "first"}]


def test_reopen_existing_graph_and_repeat_link(graph, tmp_path):
    graph.upsert_campaign("s1", "Archive", "")
    assert graph.link_evidence_receipt("ev-test", "s1")
    graph.close()
    with pytest.raises(RuntimeError, match="closed"):
        graph.link_evidence_receipt("ev-test", "s1")
    reopened = GraphStore(tmp_path / "history", buffer_pool_mb=96)
    try:
        assert reopened.query(LINKS) == [{"r.id": "ev-test", "c.id": "s1"}]
        assert reopened.link_evidence_receipt("ev-test", "s1")
        assert reopened.query(LINKS) == [{"r.id": "ev-test", "c.id": "s1"}]
    finally:
        reopened.close()


@pytest.mark.parametrize("lost_ack", [False, True])
def test_receipt_survives_graph_failure_and_retries_once(graph, tmp_path, monkeypatch, lost_ack):
    path = tmp_path / "evidence.sqlite"
    catalogue = ArtifactStore(tmp_path / "artifacts")
    ref = catalogue.add("table", "Archiveaudit", session_id="s1", content="private table")
    graph.upsert_campaign("s1", "Inspect the archive", "")

    def index():
        return evidence_command(
            path, "owner", "s1", catalogue, "/index-artifact", ref["id"], graph=graph
        )

    link = graph.link_evidence_receipt

    def fail(evidence_id, campaign_id):
        if lost_ack:
            link(evidence_id, campaign_id)
        raise RuntimeError("private database diagnostics")

    with monkeypatch.context() as patch:
        patch.setattr(graph, "link_evidence_receipt", fail)
        response = index()
    assert "Campaign link unconfirmed" in response
    assert "private" not in response
    with Engine(path, "owner") as engine:
        (receipt,) = engine.query("Archiveaudit")
        assert receipt["evidence_id"] in response
        assert receipt["kind"] == "annotation"
        assert receipt["source_id"] == ref["id"]
        assert receipt["campaign_id"] == "s1"
    assert "Linked to this session" in index()
    assert graph.query(LINKS) == [{"r.id": receipt["evidence_id"], "c.id": "s1"}]
    with Engine(path, "owner") as engine:
        assert engine.query("Archiveaudit") == [receipt]
    with Engine(path, "other") as engine:
        assert engine.get_evidence(receipt["evidence_id"]) is None
