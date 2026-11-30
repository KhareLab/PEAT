"""HTTP identity comes from the operator credential map, never the payload."""

import pytest
from designagent.wisdom.service import create_app
from fastapi.testclient import TestClient

ALICE = "a" * 32
BOB = "b" * 32


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "http.db", {ALICE: "alice", BOB: "bob"})) as client:
        yield client


def headers(token=ALICE):
    return {"Authorization": "Bearer " + token}


def payload():
    return {
        "source_id": "private-run",
        "title": "Private fixture",
        "text": "PRIVATE-17",
        "kind": "synthetic",
        "context": {"simulated": True},
    }


def test_requires_authentication(client):
    assert client.get("/status").status_code == 401
    assert client.get("/status", headers=headers("wrong")).status_code == 401


def test_http_ingest_query_restart_and_known_id_isolation(client):
    response = client.post("/evidence", headers=headers(), json=payload())
    assert response.status_code == 200
    eid = response.json()["evidence_id"]
    assert response.json()["owner"] == "alice"
    assert client.get("/query?q=PRIVATE-17", headers=headers()).json()[0]["evidence_id"] == eid
    assert client.get("/query?q=PRIVATE-17&relationships=true", headers=headers(BOB)).json() == []
    assert client.get(f"/evidence/{eid}", headers=headers(BOB)).status_code == 404
    assert client.get(f"/evidence/{eid}/relationships", headers=headers(BOB)).status_code == 404
    assert client.get("/status", headers=headers(BOB)).json()["evidence"] == 0


def test_owner_spoofing_and_bounds_rejected(client):
    assert (
        client.post("/evidence", headers=headers(), json={**payload(), "owner": "bob"}).status_code
        == 422
    )
    assert client.get("/query?q=x&top_k=1000", headers=headers()).status_code == 422


def test_update_retry_and_collision(client):
    event = {"event_id": "event-1", "evidence": payload()}
    a = client.post("/updates", headers=headers(), json=event)
    b = client.post("/updates", headers=headers(), json=event)
    assert a.status_code == b.status_code == 200
    assert a.json()["evidence_id"] == b.json()["evidence_id"]
    event["evidence"]["text"] = "different payload"
    assert client.post("/updates", headers=headers(), json=event).status_code == 400


def test_rejects_unprovisioned_service():
    with pytest.raises(ValueError):
        create_app("unused.db", {"weak": "alice"})


def test_non_ascii_bearer_is_rejected_without_server_error(client):
    assert client.get("/status", headers={b"authorization": b"Bearer \xff"}).status_code == 401
