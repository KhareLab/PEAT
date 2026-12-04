"""Optional standalone HTTP adapter, deliberately absent from the PEAT app.

Local testing: configure WISDOM_API_TOKEN (>=24 chars), WISDOM_OWNER and WISDOM_DB,
then run `python -m designagent.wisdom.service`. Bind is loopback only.
"""

import os
import secrets
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field

from .engine import Engine, Evidence
from .grounding import SourceQuestion, answer
from .jobs import JobConflict, JobQueue, Update


def create_app(db_path: str | Path, tokens: Mapping[str, str]) -> FastAPI:
    """Map operator-provisioned bearer credentials to trusted owner scopes.

    This tiny adapter is for local experiments. Production should use PEAT's
    authenticated user identity, TLS, request limits and an operational policy.
    """
    credentials = dict(tokens)
    if not credentials or any(len(t) < 24 or not owner.strip() for t, owner in credentials.items()):
        raise ValueError("provision nonempty owners and bearer tokens of at least 24 characters")
    app = FastAPI(title="PEAT Wisdom Engine experiment")
    bearer = HTTPBearer(auto_error=False)

    def scoped_owner(
        auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> str:
        owner = None
        if auth is not None:
            for token, candidate in credentials.items():
                if secrets.compare_digest(token.encode("utf-8"), auth.credentials.encode("utf-8")):
                    owner = candidate
        if owner is None:
            raise HTTPException(401, "valid bearer credential required")
        return owner

    def scoped_engine(owner: Annotated[str, Depends(scoped_owner)]) -> Iterator[Engine]:
        with Engine(db_path, owner) as engine:
            yield engine

    def scoped_queue(owner: Annotated[str, Depends(scoped_owner)]) -> Iterator[JobQueue]:
        with JobQueue(db_path, owner) as queue:
            yield queue

    @app.exception_handler(JobConflict)
    async def conflicting_job(request, exc):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def bad_update(request, exc):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/status")
    def status(engine: Annotated[Engine, Depends(scoped_engine)]):
        return engine.get_status()

    @app.post("/evidence")
    def ingest(evidence: Evidence, engine: Annotated[Engine, Depends(scoped_engine)]):
        return engine.ingest_evidence(evidence)

    @app.post("/updates")
    def update(body: Update, engine: Annotated[Engine, Depends(scoped_engine)]):
        return engine.apply_update(
            body.event_id, body.evidence, [edge.model_dump() for edge in body.relationships]
        )

    @app.post("/jobs", status_code=202)
    def enqueue(body: Update, queue: Annotated[JobQueue, Depends(scoped_queue)]):
        return queue.enqueue(body)

    @app.get("/jobs/status")
    def jobs_status(queue: Annotated[JobQueue, Depends(scoped_queue)]):
        return queue.status()

    @app.get("/jobs")
    def jobs(
        queue: Annotated[JobQueue, Depends(scoped_queue)],
        limit: Annotated[int, Field(ge=1, le=100)] = 50,
    ):
        return queue.list(limit)

    @app.get("/jobs/{job_id}")
    def job(job_id: str, queue: Annotated[JobQueue, Depends(scoped_queue)]):
        result = queue.get(job_id)
        if result is None:
            raise HTTPException(404, "job not found")
        return result

    @app.post("/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, queue: Annotated[JobQueue, Depends(scoped_queue)]):
        result = queue.cancel(job_id)
        if result is None:
            raise HTTPException(404, "job not found")
        return result

    @app.post("/answers")
    def source_answer(body: SourceQuestion, engine: Annotated[Engine, Depends(scoped_engine)]):
        return answer(engine, body)

    @app.get("/query")
    def query(
        q: Annotated[str, Field(max_length=2000)],
        engine: Annotated[Engine, Depends(scoped_engine)],
        top_k: Annotated[int, Field(ge=1, le=50)] = 5,
        relationships: bool = False,
    ):
        return engine.query(q, top_k, relationships)

    @app.get("/evidence/{evidence_id}")
    def get(evidence_id: str, engine: Annotated[Engine, Depends(scoped_engine)]):
        result = engine.get_evidence(evidence_id)
        if result is None:
            raise HTTPException(404, "evidence not found")
        return result

    @app.get("/evidence/{evidence_id}/relationships")
    def edges(evidence_id: str, engine: Annotated[Engine, Depends(scoped_engine)]):
        if engine.get_evidence(evidence_id) is None:
            raise HTTPException(404, "evidence not found")
        return engine.get_relationships(evidence_id)

    return app


def main() -> None:
    import uvicorn

    app = create_app(
        os.environ["WISDOM_DB"], {os.environ["WISDOM_API_TOKEN"]: os.environ["WISDOM_OWNER"]}
    )
    uvicorn.run(app, host="127.0.0.1", port=8011)


if __name__ == "__main__":
    main()
