"""Durable, owner-scoped queue for approved local evidence updates only."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .engine import Engine, Evidence, Relationship


class Update(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(min_length=1, max_length=512)
    evidence: Evidence
    relationships: list[Relationship] = Field(default_factory=list, max_length=100)


class JobConflict(ValueError):
    """A stable event identifier was reused or an active job cannot be cancelled."""


_SCHEMA = """
CREATE TABLE IF NOT EXISTS wisdom_jobs (
    job_id TEXT PRIMARY KEY, owner TEXT NOT NULL, event_id TEXT NOT NULL,
    payload TEXT NOT NULL, payload_hash TEXT NOT NULL, state TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, available_at REAL NOT NULL,
    lease_until REAL, lease_token TEXT, error TEXT NOT NULL DEFAULT '',
    result_id TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL,
    UNIQUE(owner,event_id)
);
CREATE INDEX IF NOT EXISTS wisdom_job_ready ON wisdom_jobs(owner,state,available_at);
CREATE TABLE IF NOT EXISTS wisdom_job_audit (
    sequence INTEGER PRIMARY KEY, job_id TEXT NOT NULL, owner TEXT NOT NULL,
    at REAL NOT NULL, action TEXT NOT NULL, attempt INTEGER NOT NULL
);
"""


class JobQueue:
    """At-least-once processing with idempotent effects and bounded local payloads.

    The owner is trusted application identity, never an input payload field.
    A lease fences queue state; Engine event IDs deduplicate effects if a worker
    dies after committing evidence but before acknowledging the job.
    """

    def __init__(self, db_path: str | Path, owner: str, clock: Callable[[], float] = time.time):
        if not isinstance(owner, str) or not owner.strip() or len(owner) > 256:
            raise ValueError("a trusted nonempty owner scope is required")
        self.path, self.owner, self.clock = Path(db_path), owner, clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(self.path), timeout=10, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(_SCHEMA)

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _audit(self, job_id: str, action: str, attempt: int):
        self._db.execute(
            "INSERT INTO wisdom_job_audit(job_id,owner,at,action,attempt) VALUES(?,?,?,?,?)",
            (job_id, self.owner, self.clock(), action, attempt),
        )

    def enqueue(self, update: Update) -> dict:
        update = Update.model_validate(update.model_dump())
        if not update.event_id.strip():
            raise ValueError("event_id must contain text")
        payload = json.dumps(update.model_dump(mode="json"), sort_keys=True, allow_nan=False)
        if len(payload.encode("utf-8")) > 512_000:
            raise ValueError("update exceeds 512000 bytes")
        digest = hashlib.sha256(payload.encode()).hexdigest()
        job_id = (
            "job-" + hashlib.sha256(json.dumps([self.owner, update.event_id]).encode()).hexdigest()
        )
        now = self.clock()
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            old = self._db.execute(
                "SELECT payload_hash FROM wisdom_jobs WHERE owner=? AND event_id=?",
                (self.owner, update.event_id),
            ).fetchone()
            if old:
                if old["payload_hash"] != digest:
                    raise JobConflict("event_id already queued with a different payload")
            else:
                active = self._db.execute(
                    "SELECT count(*) FROM wisdom_jobs WHERE owner=? "
                    "AND state IN ('queued','running','retry')",
                    (self.owner,),
                ).fetchone()[0]
                if active >= 1000:
                    raise JobConflict("owner queue limit of 1000 active jobs reached")
                self._db.execute(
                    "INSERT INTO wisdom_jobs(job_id,owner,event_id,payload,payload_hash,state,"
                    "available_at,created_at,updated_at) VALUES(?,?,?,?,?,'queued',?,?,?)",
                    (job_id, self.owner, update.event_id, payload, digest, now, now, now),
                )
                self._audit(job_id, "queued", 0)
        return self.get(job_id)

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            row = self._db.execute(
                "SELECT job_id,event_id,state,attempts,available_at,lease_until,error,result_id,"
                "created_at,updated_at FROM wisdom_jobs WHERE owner=? AND job_id=?",
                (self.owner, job_id),
            ).fetchone()
            if row is None:
                return None
            history = [
                dict(r)
                for r in self._db.execute(
                    "SELECT at,action,attempt FROM wisdom_job_audit WHERE owner=? AND job_id=? "
                    "ORDER BY sequence LIMIT 100",
                    (self.owner, job_id),
                )
            ]
            return {**dict(row), "history": history}

    def enqueue_scheduled(self, update: Update, schedule_id: str, interval_seconds: int = 3600):
        """Register at most one approved payload per named UTC wall-clock interval."""
        if not isinstance(schedule_id, str) or not schedule_id.strip() or len(schedule_id) > 256:
            raise ValueError("schedule_id must be nonempty and <=256 characters")
        if type(interval_seconds) is not int or not 60 <= interval_seconds <= 86400:
            raise ValueError("interval_seconds must be an integer in [60,86400]")
        slot = int(self.clock() // interval_seconds)
        event = "scheduled:" + hashlib.sha256(schedule_id.encode()).hexdigest() + f":{slot}"
        return self.enqueue(update.model_copy(update={"event_id": event}))

    def list(self, limit: int = 50) -> list[dict]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer in [1,100]")
        with self._lock:
            ids = self._db.execute(
                "SELECT job_id FROM wisdom_jobs WHERE owner=? ORDER BY created_at,job_id LIMIT ?",
                (self.owner, limit),
            ).fetchall()
            return [self.get(row[0]) for row in ids]

    def status(self) -> dict:
        with self._lock:
            counts = {
                r[0]: r[1]
                for r in self._db.execute(
                    "SELECT state,count(*) FROM wisdom_jobs WHERE owner=? GROUP BY state",
                    (self.owner,),
                )
            }
        return {"owner": self.owner, "counts": counts, "operation": "local_evidence_update"}

    def claim(self, lease_seconds: int = 60) -> dict | None:
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 300:
            raise ValueError("lease_seconds must be an integer in [1,300]")
        now = self.clock()
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            expired = self._db.execute(
                "SELECT job_id,attempts FROM wisdom_jobs WHERE owner=? AND state='running' "
                "AND lease_until<=? AND attempts>=3",
                (self.owner, now),
            ).fetchall()
            for row in expired:
                self._db.execute(
                    "UPDATE wisdom_jobs SET state='dead_letter',error='lease_exhausted',"
                    "lease_until=NULL,lease_token=NULL,updated_at=? WHERE job_id=? AND owner=?",
                    (now, row["job_id"], self.owner),
                )
                self._audit(row["job_id"], "dead_letter:lease_exhausted", row["attempts"])
            row = self._db.execute(
                "SELECT * FROM wisdom_jobs WHERE owner=? AND attempts<3 AND "
                "((state IN ('queued','retry') AND available_at<=?) OR "
                "(state='running' AND lease_until<=?)) ORDER BY created_at,job_id LIMIT 1",
                (self.owner, now, now),
            ).fetchone()
            if row is None:
                return None
            token = uuid.uuid4().hex
            self._db.execute(
                "UPDATE wisdom_jobs SET state='running',attempts=attempts+1,lease_until=?,"
                "lease_token=?,updated_at=? WHERE owner=? AND job_id=?",
                (now + lease_seconds, token, now, self.owner, row["job_id"]),
            )
            self._audit(
                row["job_id"],
                "reclaimed" if row["state"] == "running" else "claimed",
                row["attempts"] + 1,
            )
            return {
                "job_id": row["job_id"],
                "lease_token": token,
                "update": Update.model_validate_json(row["payload"]),
            }

    def _finish(self, claim: dict, state: str, error: str = "", result_id: str | None = None):
        now = self.clock()
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            row = self._db.execute(
                "SELECT attempts FROM wisdom_jobs WHERE owner=? AND job_id=? AND state='running' "
                "AND lease_token=? AND lease_until>?",
                (self.owner, claim["job_id"], claim["lease_token"], now),
            ).fetchone()
            if row is None:
                return False
            if state == "retry" and row["attempts"] >= 3:
                state = "dead_letter"
            self._db.execute(
                "UPDATE wisdom_jobs SET state=?,error=?,result_id=?,available_at=?,"
                "lease_until=NULL,lease_token=NULL,updated_at=? WHERE owner=? AND job_id=?",
                (
                    state,
                    error,
                    result_id,
                    now + 2 ** row["attempts"],
                    now,
                    self.owner,
                    claim["job_id"],
                ),
            )
            self._audit(claim["job_id"], state + (":" + error if error else ""), row["attempts"])
            return True

    def run_once(self, lease_seconds: int = 60) -> dict | None:
        claim = self.claim(lease_seconds)
        if claim is None:
            return None
        update = claim["update"]
        try:
            with Engine(self.path, self.owner) as engine:
                result = engine.apply_update(
                    update.event_id, update.evidence, [e.model_dump() for e in update.relationships]
                )
        except ValueError:
            self._finish(claim, "failed", "invalid_update")
        except Exception:
            # Persist only a classification: exception text may contain private payloads.
            self._finish(claim, "retry", "processing_error")
        else:
            self._finish(claim, "succeeded", result_id=result["evidence_id"])
        return self.get(claim["job_id"])

    def run(self, max_jobs: int = 10, max_seconds: int = 30) -> list[dict]:
        if type(max_jobs) is not int or not 1 <= max_jobs <= 100:
            raise ValueError("max_jobs must be an integer in [1,100]")
        if type(max_seconds) is not int or not 1 <= max_seconds <= 300:
            raise ValueError("max_seconds must be an integer in [1,300]")
        deadline = time.monotonic() + max_seconds
        results = []
        while len(results) < max_jobs and time.monotonic() < deadline:
            result = self.run_once()
            if result is None:
                break
            results.append(result)
        return results

    def cancel(self, job_id: str) -> dict | None:
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            row = self._db.execute(
                "SELECT state,attempts FROM wisdom_jobs WHERE owner=? AND job_id=?",
                (self.owner, job_id),
            ).fetchone()
            if row is None:
                return None
            if row["state"] == "cancelled":
                return self.get(job_id)
            if row["state"] not in ("queued", "retry"):
                raise JobConflict("only unclaimed queued or retry jobs can be cancelled")
            self._db.execute(
                "UPDATE wisdom_jobs SET state='cancelled',updated_at=? WHERE owner=? AND job_id=?",
                (self.clock(), self.owner, job_id),
            )
            self._audit(job_id, "cancelled", row["attempts"])
        return self.get(job_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--max-jobs", type=int, default=10)
    parser.add_argument("--max-seconds", type=int, default=30)
    parser.add_argument(
        "--enqueue-file", help="approved Update JSON; never instructions or commands"
    )
    parser.add_argument("--schedule-id", help="deduplicate this approved file per hourly UTC slot")
    args = parser.parse_args()
    with JobQueue(args.db, args.owner) as queue:
        if args.schedule_id and not args.enqueue_file:
            parser.error("--schedule-id requires --enqueue-file")
        if args.enqueue_file:
            with open(args.enqueue_file, "rb") as source:
                raw = source.read(512_001)
            if len(raw) > 512_000:
                parser.error("approved update file exceeds 512000 bytes")
            update = Update.model_validate_json(raw)
            if args.schedule_id:
                queue.enqueue_scheduled(update, args.schedule_id)
            else:
                queue.enqueue(update)
        print(
            json.dumps(
                {"processed": queue.run(args.max_jobs, args.max_seconds), "status": queue.status()},
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
