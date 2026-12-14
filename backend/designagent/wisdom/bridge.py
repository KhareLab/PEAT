"""Explicit PEAT commands for finding evidence or adding one artifact catalogue receipt."""

import logging
import re
from pathlib import Path

from ..artifacts.store import ArtifactStore
from ..lake.graph import GraphStore
from .engine import Engine, Evidence

log = logging.getLogger(__name__)


def quoted(value: str) -> str:
    # An indented Markdown block keeps scientific text and titles inert in the chat renderer.
    return "\n".join("    " + line for line in value.splitlines())


def evidence_command(
    path: Path,
    owner: str,
    session: str,
    artifacts: ArtifactStore,
    verb: str,
    argument: str,
    *,
    graph: GraphStore,
) -> str:
    """The chat adapter authenticates the owner and authorizes the session."""
    if not argument or len(argument) > 2000:
        return "Supply a search phrase or a single session artifact identifier."
    with Engine(path, owner) as engine:
        if verb == "/index-artifact":
            record = artifacts.get(argument)
            if not session or not record or record["session_id"] != session:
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
            # SQLite commits first. Re-indexing reuses the immutable ID and retries
            # the graph write even when the original evidence was already present.
            message = f"Saved the artifact catalogue receipt as {saved['evidence_id']}."
            try:
                linked = graph.link_evidence_receipt(saved["evidence_id"], session)
            except (OSError, RuntimeError):
                log.warning("Could not confirm the campaign link for a Wisdom receipt")
                return message + " Campaign link unconfirmed. Retry with the same artifact ID."
            if not linked:
                return message + " No campaign yet. Re-index after this session has a campaign."
            return message + " Linked to this session's campaign."
        if verb != "/evidence":
            raise ValueError("unknown evidence command")
        # Never turn a missing or inaccessible citation into a fuzzy text match.
        citation = argument.strip().removesuffix(".")
        if re.fullmatch(r"ev-[0-9a-f]{64}", citation):
            record = engine.get_evidence(citation)
            rows = [record] if record else []
        else:
            rows = engine.query(argument, top_k=3)
        if not rows:
            return "No matching research evidence in your workspace."
        return "Matching research evidence\n\n" + "\n\n".join(_excerpt(r) for r in rows)


def _excerpt(row: dict) -> str:
    kind = row["kind"]
    basis = ""
    if kind == "interpretation":
        kind = "Derived interpretation"
    supports = row["supports"]
    if supports:
        basis = "\nDerived from " + ", ".join(supports[:3])
        if len(supports) > 3:
            basis += f" (+{len(supports) - 3} more)"
        basis += "\nInspect a supporting record with /evidence <ID>"
    doi = f"\nDOI {row['doi']}" if row["doi"] else ""
    return quoted(
        f"{kind} | {row['source_id']} | {row['section']}\n"
        f"{row['title']}\n{row['text'][:360]}{doi}\nCitation {row['evidence_id']}{basis}"
    )
