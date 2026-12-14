"""Durable claims, crash replay, bounded workers and authenticated isolation."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from designagent.wisdom.engine import Engine, Evidence, Relationship
from designagent.wisdom.jobs import JobConflict, JobQueue, Update
from designagent.wisdom.service import create_app
from fastapi.testclient import TestClient


def update(event="event-1", text="durable fixture"):
    return Update(
        event_id=event,
        evidence=Evidence(
            source_id="fixture",
            title="Offline queue fixture",
            text=text,
            kind="synthetic",
            context={"simulated": True},
        ),
    )


def test_independent_queues_claim_one_job_once(tmp_path):
    path = tmp_path / "queue.db"
    with JobQueue(path, "alice") as queue:
        job = queue.enqueue(update())
    with JobQueue(path, "alice") as first, JobQueue(path, "alice") as second:
        with ThreadPoolExecutor(2) as workers:
            claims = list(workers.map(lambda q: q.claim(), [first, second]))
        assert sum(c is not None for c in claims) == 1
        assert first.get(job["job_id"])["attempts"] == 1


def test_crash_after_effect_commit_replays_without_duplicate(tmp_path, monkeypatch):
    path, now = tmp_path / "queue.db", [1000.0]
    with JobQueue(path, "alice", lambda: now[0]) as queue:
        job = queue.enqueue(update())

        def crash(*args, **kwargs):
            raise RuntimeError("simulated process interruption before acknowledgement")

        monkeypatch.setattr(queue, "_finish", crash)
        with pytest.raises(RuntimeError):
            queue.run_once()
        assert queue.get(job["job_id"])["state"] == "running"
    now[0] += 61
    with JobQueue(path, "alice", lambda: now[0]) as restarted:
        result = restarted.run_once()
        assert result["state"] == "succeeded" and result["attempts"] == 2
        assert [h["action"] for h in result["history"]] == [
            "queued",
            "claimed",
            "reclaimed",
            "succeeded",
        ]
    with Engine(path, "alice") as engine:
        assert engine.get_status()["events"] == engine.get_status()["evidence"] == 1


def test_stale_worker_cannot_acknowledge_new_lease(tmp_path):
    path, now = tmp_path / "queue.db", [1000.0]
    with JobQueue(path, "alice", lambda: now[0]) as queue:
        job = queue.enqueue(update())
        stale = queue.claim(1)
        now[0] += 2
        current = queue.claim(10)
        assert current["lease_token"] != stale["lease_token"]
        assert not queue._finish(stale, "failed", "stale")
        assert queue.get(job["job_id"])["state"] == "running"
        assert queue._finish(current, "succeeded", result_id="test-only")


def test_abandoned_claims_eventually_dead_letter(tmp_path):
    now = [1000.0]
    with JobQueue(tmp_path / "queue.db", "alice", lambda: now[0]) as queue:
        job = queue.enqueue(update())
        for _ in range(3):
            assert queue.claim(1)
            now[0] += 2
        assert queue.claim() is None
        result = queue.get(job["job_id"])
        assert result["state"] == "dead_letter" and result["attempts"] == 3
        assert result["error"] == "lease_exhausted"


def test_transient_failures_back_off_and_hide_exception_values(tmp_path, monkeypatch):
    now = [1000.0]

    def unavailable(*args, **kwargs):
        raise OSError("SECRET_INPUT_MUST_NOT_APPEAR")

    monkeypatch.setattr(Engine, "apply_update", unavailable)
    with JobQueue(tmp_path / "queue.db", "alice", lambda: now[0]) as queue:
        job = queue.enqueue(update())
        for attempt in range(1, 4):
            result = queue.run_once()
            assert result["attempts"] == attempt
            assert "SECRET_INPUT" not in json.dumps(result)
            assert queue.run_once() is None
            now[0] += 2**attempt
        assert queue.get(job["job_id"])["state"] == "dead_letter"


def test_invalid_relationship_fails_transactionally(tmp_path):
    payload = update()
    payload.relationships = [
        Relationship(
            source_id="missing",
            target_id="other",
            kind="SUPPORTS",
            evidence_id="missing",
        )
    ]
    path = tmp_path / "queue.db"
    with JobQueue(path, "alice") as queue:
        queue.enqueue(payload)
        result = queue.run_once()
        assert result["state"] == "failed" and result["error"] == "invalid_update"
    with Engine(path, "alice") as engine:
        assert engine.get_status()["evidence"] == engine.get_status()["events"] == 0


def test_retry_ids_owner_isolation_cancel_and_limits(tmp_path):
    path = tmp_path / "queue.db"
    with JobQueue(path, "alice") as alice, JobQueue(path, "bob") as bob:
        job = alice.enqueue(update())
        assert alice.enqueue(update())["job_id"] == job["job_id"]
        with pytest.raises(JobConflict):
            alice.enqueue(update(text="changed"))
        assert bob.get(job["job_id"]) is None and bob.cancel(job["job_id"]) is None
        assert bob.list() == [] and bob.status()["counts"] == {}
        assert bob.enqueue(update())["job_id"] != job["job_id"]
        assert alice.cancel(job["job_id"])["state"] == "cancelled"
        assert alice.cancel(job["job_id"])["state"] == "cancelled"
        assert alice.run_once() is None
        for action in (
            lambda: alice.run(101),
            lambda: alice.run(max_seconds=0),
            lambda: alice.claim(301),
            lambda: alice.list(101),
        ):
            with pytest.raises(ValueError):
                action()
        active = alice.enqueue(update("active"))
        alice.claim()
        with pytest.raises(JobConflict):
            alice.cancel(active["job_id"])


def test_schedule_slot_deduplication_and_bounded_drain(tmp_path):
    now = [7200.0]
    with JobQueue(tmp_path / "queue.db", "alice", lambda: now[0]) as queue:
        first = queue.enqueue_scheduled(update(), "approved-hourly-fixture")
        assert queue.enqueue_scheduled(update(), "approved-hourly-fixture") == first
        with pytest.raises(JobConflict):
            queue.enqueue_scheduled(update(text="changed template"), "approved-hourly-fixture")
        now[0] += 3600
        second = queue.enqueue_scheduled(update(), "approved-hourly-fixture")
        assert second["job_id"] != first["job_id"]
        assert len(queue.run(max_jobs=1)) == 1
        assert queue.status()["counts"] == {"queued": 1, "succeeded": 1}


def test_service_jobs_authentication_isolation_and_status(tmp_path):
    path, alice, bob = tmp_path / "queue.db", "a" * 32, "b" * 32
    a, b = {"Authorization": "Bearer " + alice}, {"Authorization": "Bearer " + bob}
    with TestClient(create_app(path, {alice: "alice", bob: "bob"})) as client:
        assert client.post("/jobs", json=update().model_dump(mode="json")).status_code == 401
        response = client.post("/jobs", headers=a, json=update().model_dump(mode="json"))
        assert response.status_code == 202
        job_id = response.json()["job_id"]
        assert client.get(f"/jobs/{job_id}", headers=b).status_code == 404
        assert client.post(f"/jobs/{job_id}/cancel", headers=b).status_code == 404
        assert client.get("/jobs", headers=b).json() == []
        assert client.get("/jobs/status", headers=b).json()["counts"] == {}
        assert client.get("/jobs?limit=101", headers=a).status_code == 422
        spoof = {**update().model_dump(mode="json"), "owner": "bob", "command": "touch bad"}
        assert client.post("/jobs", headers=a, json=spoof).status_code == 422
        changed = update(text="collision").model_dump(mode="json")
        assert client.post("/jobs", headers=a, json=changed).status_code == 409
        with JobQueue(path, "alice") as worker:
            assert worker.run_once()["state"] == "succeeded"
        result = client.get(f"/jobs/{job_id}", headers=a).json()
        assert result["state"] == "succeeded" and "payload" not in result
        assert "lease_token" not in result
        assert client.get(f"/evidence/{result['result_id']}", headers=b).status_code == 404


def test_offline_cli_restarts_and_processes_existing_queue(tmp_path):
    path = tmp_path / "queue.db"
    with JobQueue(path, "alice") as queue:
        queue.enqueue(update())
    command = [
        sys.executable,
        "-m",
        "designagent.wisdom.jobs",
        "--db",
        str(path),
        "--owner",
        "alice",
        "--max-jobs",
        "1",
        "--max-seconds",
        "5",
    ]
    first = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
    assert json.loads(first.stdout)["processed"][0]["state"] == "succeeded"
    again = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
    assert json.loads(again.stdout)["processed"] == []
