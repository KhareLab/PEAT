"""Owner-scoped evidence, transactional updates, and bounded passage retrieval.

Identity here is supplied by a trusted application, never by an HTTP request body.
This experimental database is separate from PEAT's production data lake.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(min_length=1, max_length=256)
    title: str = Field(min_length=1, max_length=1000)
    text: str = Field(min_length=1, max_length=100_000)
    kind: Literal[
        "literature", "annotation", "computational", "human", "interpretation", "synthetic"
    ]
    section: str = Field(default="", max_length=1000)
    source_url: str = Field(default="", max_length=2000)
    doi: str = Field(default="", max_length=256)
    access: Literal[
        "full_text", "abstract_only", "no_doi", "retrieval_failure", "restricted", "not_applicable"
    ] = "not_applicable"
    campaign_id: str = Field(default="", max_length=256)
    artifact_ref: str = Field(default="", max_length=2000)
    context: dict[str, Any] = Field(default_factory=dict)
    entities: tuple[str, ...] = ()
    supports: tuple[str, ...] = ()
    revision: int = Field(default=1, ge=1, strict=True)

    @model_validator(mode="after")
    def validate_provenance(self) -> Evidence:
        if not all(s.strip() for s in (self.source_id, self.title, self.text)):
            raise ValueError("source_id, title and text must contain non-whitespace text")
        if self.kind == "interpretation" and not self.supports:
            raise ValueError("interpretations require supporting evidence identifiers")
        if self.doi and self.access == "no_doi":
            raise ValueError("no_doi access status cannot accompany a DOI")
        if self.source_url and not self.source_url.startswith(("https://", "http://")):
            raise ValueError("source_url must be an HTTP(S) reference, never an executable URI")
        if len(self.entities) > 100 or any(not e.strip() or len(e) > 256 for e in self.entities):
            raise ValueError(
                "entities must be at most 100 nonempty identifiers of <=256 characters"
            )
        if len(self.supports) > 100:
            raise ValueError("at most 100 supporting evidence identifiers")
        if len(_canonical(self.context)) > 20_000:
            raise ValueError("context exceeds 20000 characters; use an artifact reference")
        return self


class Relationship(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_id: str = Field(min_length=1, max_length=128)
    target_id: str = Field(min_length=1, max_length=128)
    kind: Literal["SUPPORTS", "CONTRADICTS", "DERIVED_FROM", "REFERENCES", "SUPERSEDES"]
    evidence_id: str = Field(min_length=1, max_length=128)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS evidence (
    evidence_id TEXT PRIMARY KEY, owner TEXT NOT NULL, payload TEXT NOT NULL,
    content_hash TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS evidence_owner ON evidence(owner);
CREATE TABLE IF NOT EXISTS relationships (
    owner TEXT NOT NULL, source_id TEXT NOT NULL REFERENCES evidence(evidence_id),
    target_id TEXT NOT NULL REFERENCES evidence(evidence_id), kind TEXT NOT NULL,
    evidence_id TEXT NOT NULL REFERENCES evidence(evidence_id),
    PRIMARY KEY(owner, source_id, target_id, kind, evidence_id)
);
CREATE INDEX IF NOT EXISTS relationship_target ON relationships(owner, target_id);
CREATE TABLE IF NOT EXISTS events (
    owner TEXT NOT NULL, event_id TEXT NOT NULL, payload_hash TEXT NOT NULL,
    evidence_id TEXT NOT NULL REFERENCES evidence(evidence_id),
    PRIMARY KEY(owner, event_id)
);
"""


def connect_wisdom(path: Path) -> sqlite3.Connection:
    """Reject a misconfigured PEAT lake or auth path before changing any database settings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
    db.row_factory = sqlite3.Row
    try:
        app_id = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1, 2):
            raise ValueError(f"unsupported Wisdom schema version {version}")
        if app_id not in (0, 0x50454157):
            raise ValueError("expected a dedicated Wisdom database")
        if not app_id:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            legacy = {"evidence", "relationships", "events"} <= tables
            queue_only = tables == {"wisdom_jobs", "wisdom_job_audit"}
            if tables and not (legacy or queue_only):
                raise ValueError("expected a dedicated Wisdom database")
            db.execute("PRAGMA application_id=0x50454157")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        return db
    except BaseException:
        db.close()
        raise


class Engine:
    """Synchronous service core. Call through asyncio.to_thread from async PEAT nodes.

    Each instance has a trusted owner scope. Use authenticated identity at the adapter;
    the constructor itself is not an authentication mechanism.
    """

    def __init__(self, db_path: str | Path, owner: str):
        if not isinstance(owner, str) or not owner.strip() or len(owner) > 256:
            raise ValueError("a trusted nonempty owner scope is required")
        self.owner = owner
        path = Path(db_path)
        self._lock = threading.RLock()
        self._db = connect_wisdom(path)
        self._db.executescript(_SCHEMA)
        # A generated identifier, never caller SQL. Per-owner FTS also isolates BM25 statistics.
        self._index = "passages_" + _hash(owner)
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            exists = self._db.execute(
                "SELECT 1 FROM sqlite_master WHERE name=?", (self._index,)
            ).fetchone()
            self._db.execute(f"""CREATE VIRTUAL TABLE IF NOT EXISTS {self._index} USING fts5(
                evidence_id UNINDEXED, owner UNINDEXED, title, text, entities, campaign,
                tokenize='unicode61')""")
            if exists is None:
                # Preserve evidence from the v1 prototype when opening its new owner index.
                for row in self._db.execute(
                    "SELECT evidence_id,payload FROM evidence WHERE owner=?", (owner,)
                ).fetchall():
                    data = json.loads(row["payload"])
                    self._db.execute(
                        f"INSERT INTO {self._index} VALUES(?,?,?,?,?,?)",
                        (
                            row["evidence_id"],
                            owner,
                            data["title"],
                            data["text"],
                            " ".join(data["entities"]),
                            data["campaign_id"],
                        ),
                    )
            self._db.execute("PRAGMA user_version=2")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> Engine:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _get(self, evidence_id: str) -> dict | None:
        row = self._db.execute(
            "SELECT * FROM evidence WHERE evidence_id=? AND owner=?",
            (evidence_id, self.owner),
        ).fetchone()
        if row is None:
            return None
        payload = json.loads(row["payload"])
        return {
            **payload,
            "doi_status": "present" if payload["doi"] else "missing",
            **{key: row[key] for key in ("evidence_id", "owner", "content_hash", "created_at")},
        }

    def get_evidence(self, evidence_id: str) -> dict | None:
        with self._lock:
            return self._get(evidence_id)

    def _insert(self, evidence: Evidence) -> dict:
        # Revalidate at persistence: nested context values in a frozen model can still mutate.
        evidence = Evidence.model_validate(evidence.model_dump())
        payload = _canonical(evidence.model_dump(mode="json"))
        eid = "ev-" + _hash(_canonical([self.owner, payload]))
        existing = self._get(eid)
        if existing is not None:
            return existing
        for support in evidence.supports:
            if self._get(support) is None:
                raise ValueError("supporting evidence is absent or outside the owner scope")
        now = datetime.now(timezone.utc).isoformat()
        self._db.execute(
            "INSERT INTO evidence VALUES(?,?,?,?,?)",
            (eid, self.owner, payload, _hash(evidence.text), now),
        )
        # FTS and evidence commit in the SAME SQLite transaction, never separate databases.
        self._db.execute(
            f"INSERT INTO {self._index} VALUES(?,?,?,?,?,?)",
            (
                eid,
                self.owner,
                evidence.title,
                evidence.text,
                " ".join(evidence.entities),
                evidence.campaign_id,
            ),
        )
        for support in evidence.supports:
            self._edge(
                Relationship(
                    source_id=eid, target_id=support, kind="DERIVED_FROM", evidence_id=support
                )
            )
        return self._get(eid)

    def _edge(self, edge: Relationship) -> None:
        for eid in (edge.source_id, edge.target_id, edge.evidence_id):
            if self._get(eid) is None:
                raise ValueError(
                    "relationship endpoint or provenance is absent/outside owner scope"
                )
        if edge.source_id == edge.target_id:
            raise ValueError("self relationships are not supported")
        self._db.execute(
            "INSERT OR IGNORE INTO relationships VALUES(?,?,?,?,?)",
            (self.owner, edge.source_id, edge.target_id, edge.kind, edge.evidence_id),
        )

    def ingest_evidence(self, evidence: Evidence) -> dict:
        return self.apply_update(
            "ingest:" + _hash(_canonical(evidence.model_dump(mode="json"))), evidence
        )

    def apply_update(
        self, event_id: str, evidence: Evidence, relationships: list[dict] | None = None
    ) -> dict:
        """Retry safe; reusing an event ID for different input is an explicit error."""
        if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 512:
            raise ValueError("event_id must be nonempty and <=512 characters")
        edges = [Relationship.model_validate(e) for e in (relationships or [])]
        if len(edges) > 100:
            raise ValueError("at most 100 relationships per update")
        digest = _hash(
            _canonical([evidence.model_dump(mode="json"), [e.model_dump() for e in edges]])
        )
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            old = self._db.execute(
                "SELECT * FROM events WHERE owner=? AND event_id=?", (self.owner, event_id)
            ).fetchone()
            if old is not None:
                if old["payload_hash"] != digest:
                    raise ValueError("event_id already used with a different payload")
                return self._get(old["evidence_id"])
            record = self._insert(evidence)
            for edge in edges:
                self._edge(edge)
            self._db.execute(
                "INSERT INTO events VALUES(?,?,?,?)",
                (self.owner, event_id, digest, record["evidence_id"]),
            )
            return record

    def get_relationships(self, evidence_id: str) -> list[dict]:
        with self._lock:
            if self._get(evidence_id) is None:
                return []
            return [
                dict(r)
                for r in self._db.execute(
                    "SELECT * FROM relationships WHERE owner=? AND (source_id=? OR target_id=?) "
                    "ORDER BY kind,source_id,target_id,evidence_id LIMIT 100",
                    (self.owner, evidence_id, evidence_id),
                )
            ]

    def review_edges(self, evidence_id: str) -> list[dict]:
        """Return explicit challenges to a record or its immediate supporting records."""
        with self._lock:
            row = self._get(evidence_id)
            if row is None:
                return []
            identifiers = [evidence_id, *row["supports"]]
            params = ",".join("?" for _ in identifiers)
            return [
                dict(edge)
                for edge in self._db.execute(
                    f"SELECT * FROM relationships WHERE owner=? AND ((kind='CONTRADICTS' "
                    f"AND source_id IN ({params})) OR (kind IN ('CONTRADICTS','SUPERSEDES') "
                    f"AND target_id IN ({params}))) ORDER BY kind,source_id,target_id,evidence_id "
                    "LIMIT 100",
                    (self.owner, *identifiers, *identifiers),
                )
            ]

    def query(self, text: str, top_k: int = 5, relationships: bool = False) -> list[dict]:
        """BM25 lexical seeds, optionally expanded one explicit provenance-backed hop.

        Retrieval scores rank passages; they are not scientific confidence values.
        """
        if type(top_k) is not int or not 1 <= top_k <= 50:
            raise ValueError("top_k must be an integer in [1,50]")
        if not isinstance(text, str) or len(text) > 2000:
            raise ValueError("query must be text of at most 2000 characters")
        tokens = list(dict.fromkeys(re.findall(r"[^\W_]+", text, re.UNICODE)))[:64]
        if not tokens:
            return []
        match = " OR ".join('"' + token + '"' for token in tokens)
        with self._lock:
            rows = self._db.execute(
                f"SELECT evidence_id,bm25({self._index}) AS rank FROM {self._index} "
                f"WHERE {self._index} MATCH ? AND owner=? ORDER BY rank,evidence_id LIMIT ?",
                (match, self.owner, top_k),
            ).fetchall()
            hits = []
            seen = set()
            for row in rows:
                eid = row["evidence_id"]
                if eid not in seen:
                    hits.append(
                        {**self._get(eid), "retrieval_score": -row["rank"], "retrieval_path": [eid]}
                    )
                    seen.add(eid)
                if relationships:
                    # shortcut: one hop without learned relevance; evaluate before scaling.
                    for edge in self.get_relationships(eid):
                        other = edge["target_id"] if edge["source_id"] == eid else edge["source_id"]
                        if other not in seen:
                            hits.append(
                                {
                                    **self._get(other),
                                    "retrieval_score": None,
                                    "retrieval_path": [eid, edge, other],
                                }
                            )
                            seen.add(other)
                if len(hits) >= top_k:
                    break
            return hits[:top_k]

    def get_status(self) -> dict:
        with self._lock:
            return {
                "schema_version": 2,
                "owner": self.owner,
                **{
                    table: self._db.execute(
                        f"SELECT count(*) FROM {table} WHERE owner=?", (self.owner,)
                    ).fetchone()[0]
                    for table in ("evidence", "relationships", "events")
                },
            }

    def maintenance(self) -> dict:
        """Explicit maintenance hook, not a background scheduler."""
        with self._lock:
            valid = self._db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            missing = self._db.execute(
                f"SELECT count(*) FROM evidence e LEFT JOIN {self._index} p "
                "ON e.evidence_id=p.evidence_id WHERE e.owner=? AND p.evidence_id IS NULL",
                (self.owner,),
            ).fetchone()[0]
            return {"sqlite_integrity": valid, "missing_index_rows": missing}
