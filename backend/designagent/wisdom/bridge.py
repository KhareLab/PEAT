"""Explicit PEAT commands for finding evidence or adding one artifact catalogue receipt."""

from pathlib import Path

from ..artifacts.store import ArtifactStore
from .engine import Engine, Evidence


def quoted(value: str) -> str:
    # An indented Markdown block keeps scientific text and titles inert in the chat renderer.
    return "\n".join("    " + line for line in value.splitlines())


def evidence_command(
    path: Path, owner: str, session: str, artifacts: ArtifactStore, verb: str, argument: str
) -> str:
    if not argument or len(argument) > 2000:
        return "Supply a search phrase or a single session artifact identifier."
    with Engine(path, owner) as engine:
        if verb == "/index-artifact":
            record = artifacts.get(argument)
            if not record or record["session_id"] != session:
                return "Artifact unavailable in this session."
            evidence = Evidence(
                kind="annotation",
                source_id=record["id"],
                title=record["title"][:1000],
                text=f"PEAT catalogued a {record['kind']} artifact in this session.",
                artifact_ref=record["url"],
                campaign_id=session,
                context={"source": "PEAT artifact catalogue", "created_at": record["created_at"]},
            )
            saved = engine.ingest_evidence(evidence)
            return f"Saved the artifact catalogue receipt as {saved['evidence_id']}."
        if verb != "/evidence":
            raise ValueError("unknown evidence command")
        rows = engine.query(argument, top_k=3)
        if not rows:
            return "No matching research evidence in your workspace."
        snippets = [
            quoted(
                f"{r['kind']} | {r['source_id']} | {r['section']}\n"
                f"{r['title']}\n{r['text'][:360]}\nCitation {r['evidence_id']}"
            )
            for r in rows
        ]
        return "Matching source excerpts\n\n" + "\n\n".join(snippets)
