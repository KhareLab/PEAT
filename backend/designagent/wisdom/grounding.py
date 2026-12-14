"""Extractive answers about specific, authorized source records."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .engine import Engine


class SourceQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_ids: list[Annotated[str, Field(min_length=1, max_length=128)]] = Field(
        min_length=1, max_length=8
    )
    field: Literal["passage", "doi", "accession", "provider", "license", "section", "access"]


def answer(engine: Engine, question: SourceQuestion) -> dict:
    claims, warnings, missing = [], [], 0
    for eid in dict.fromkeys(question.evidence_ids):
        row = engine.get_evidence(eid)
        if row is None:
            missing += 1
            continue
        field = question.field
        if field == "passage":
            value = row["text"][:600]
            locator = {"field": "text", "start": 0, "end": len(value)}
        elif field in {"accession", "provider", "license"}:
            value = row["context"].get(field)
            locator = {"field": "context." + field}
        else:
            value = row[field]
            locator = {"field": field}
        if not isinstance(value, str) or not value.strip():
            missing += 1
            continue
        claims.append(
            {
                "field": field,
                "value": value,
                "kind": row["kind"],
                "evidence_id": eid,
                "source_id": row["source_id"],
                "source_url": row["source_url"],
                "section": row["section"],
                "content_hash": row["content_hash"],
                "locator": locator,
                "derived_from": row["supports"],
            }
        )
        for edge in engine.review_edges(eid):
            if edge not in warnings:
                warnings.append(edge)
    if not claims:
        status = "insufficient_evidence"
    elif warnings:
        status = "review_required"
    elif missing:
        status = "incomplete"
    else:
        status = "source_reported"
    return {
        "status": status,
        "claims": claims,
        "review_edges": warnings,
        "unanswered_records": missing,
    }
