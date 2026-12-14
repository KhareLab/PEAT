"""Run the offline archive review experiment across two actual local service processes."""

import argparse
import hashlib
import html
import json
import multiprocessing
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import uvicorn
from designagent.wisdom.engine import Engine, Evidence
from designagent.wisdom.service import create_app

DATA = Path(__file__).resolve().parents[1] / "docs/research/wisdom-phase2"
OWNER = "archive-demo"
QUERY = "1UBQ experimental method"


def serve(db, tokens, sock, stop):
    server = uvicorn.Server(uvicorn.Config(create_app(db, tokens), log_level="error"))

    def shutdown():
        stop.wait()
        server.should_exit = True

    threading.Thread(target=shutdown, daemon=True).start()
    server.run(sockets=[sock])


@contextmanager
def service(db, key, other):
    ctx = multiprocessing.get_context("spawn")
    stop = ctx.Event()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        process = ctx.Process(target=serve, args=(db, {key: OWNER, other: "other"}, sock, stop))
        process.start()
        try:
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}",
                trust_env=False,
                headers={"Authorization": "Bearer " + key},
            ) as client:
                until = time.monotonic() + 25
                while process.is_alive() and time.monotonic() < until:
                    try:
                        client.get("/status", timeout=1).raise_for_status()
                        break
                    except httpx.TransportError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError("local service did not become ready")
                yield client
        finally:
            stop.set()
            process.join(8)
            if process.is_alive():
                process.terminate()
                process.join()


def get(client, path, **kwargs):
    response = client.get(path, **kwargs)
    response.raise_for_status()
    return response.json()


def post(client, path, payload):
    response = client.post(path, json=payload)
    response.raise_for_status()
    return response.json()


def compact(row):
    return {k: row[k] for k in ("evidence_id", "source_id", "kind", "section", "source_url")}


def review(records, source):
    current = {
        r["context"].get("verdict")
        for r in records
        if r["kind"] == "synthetic"
        and r["context"].get("scenario") == "archive-review"
        and source["evidence_id"] in r["supports"]
        and r["context"].get("digest") == source["content_hash"]
    }
    if "flagged" in current:
        return "refer to reviewer"
    if "checked" in current:
        return "reuse receipt"
    return "inspect source"


def observation(source, verdict):
    return Evidence(
        kind="synthetic",
        source_id="sim:archive-review:" + verdict,
        title="Simulated archive audit " + verdict,
        text=f"Simulated Campaign A archive audit receipt. Verdict: {verdict}.",
        campaign_id="A",
        supports=[source["evidence_id"]],
        context={
            "scenario": "archive-review",
            "verdict": verdict,
            "digest": source["content_hash"],
        },
    ).model_dump(mode="json")


def run(db):
    raw = (DATA / "corpus.json").read_bytes()
    entries = [Evidence(**r) for r in json.loads(raw)]
    with Engine(db, OWNER) as engine:
        rows = {e.source_id: engine.ingest_evidence(e) for e in entries}
        edges = json.loads((DATA / "relationships.json").read_bytes())
        for i, edge in enumerate(edges):
            rel = {k: rows[v]["evidence_id"] if k != "kind" else v for k, v in edge.items()}
            origin = Evidence.model_validate(
                {k: rows[edge["source_id"]][k] for k in Evidence.model_fields}
            )
            engine.apply_update("archive-edge:" + str(i), origin, [rel])
    source = rows["PDB:1UBQ:method"]
    other_source = rows["PDB:1D3Z:method"]
    article = rows["PMC2803126:body:11"]
    key, guest = secrets.token_urlsafe(32), secrets.token_urlsafe(32)

    def receipts(client):
        return get(client, "/query", params={"q": "archive audit", "top_k": 20})

    with service(db, key, guest) as first:
        initial = review(receipts(first), source)
        rankings = {
            mode: [
                compact(r)
                for r in get(
                    first, "/query", params={"q": QUERY, "top_k": 3, "relationships": graph}
                )
            ]
            for mode, graph in (("lexical", False), ("lexical_graph", True))
        }
        receipt = observation(source, "checked")
        job = post(first, "/jobs", {"event_id": "sim:A:check", "evidence": receipt})
        assert job["state"] == "queued"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "designagent.wisdom.jobs",
            "--db",
            str(db),
            "--owner",
            OWNER,
            "--max-jobs",
            "1",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=45,
    )
    with service(db, key, guest) as second:
        job = get(second, "/jobs/" + job["job_id"])
        assert job["state"] == "succeeded"
        checked = get(second, "/evidence/" + job["result_id"])
        after = review(receipts(second), source)
        other_entry = review(receipts(second), other_source)
        changed = review(receipts(second), {**source, "content_hash": "simulated-revision"})
        hypothesis = Evidence(
            source_id="sim:B:reuse-rule",
            kind="interpretation",
            campaign_id="B",
            title="Candidate receipt reuse rule",
            text="A matching archived passage and an "
            "unchallenged receipt may suffice to reuse a metadata check.",
            supports=[source["evidence_id"], checked["evidence_id"]],
            context={"status": "proposed", "review": "pending", "scope": "metadata review only"},
        )
        proposal = post(second, "/evidence", hypothesis.model_dump(mode="json"))
        flag = observation(source, "flagged")
        flagged = post(second, "/evidence", flag)
        edge = {
            "source_id": flagged["evidence_id"],
            "target_id": checked["evidence_id"],
            "kind": "CONTRADICTS",
            "evidence_id": flagged["evidence_id"],
        }
        post(
            second,
            "/updates",
            {"event_id": "sim:conflict", "evidence": flag, "relationships": [edge]},
        )
        challenged = review(receipts(second), source)
        revision = hypothesis.model_copy(
            update={
                "revision": 2,
                "text": "Suspend reuse for this passage pending review of the flag.",
                "supports": (proposal["evidence_id"], flagged["evidence_id"]),
                "context": {
                    "status": "contested",
                    "review": "pending",
                    "scope": "metadata review only",
                },
            }
        )
        revised = post(second, "/evidence", revision.model_dump(mode="json"))
        post(
            second,
            "/updates",
            {
                "event_id": "sim:revise",
                "evidence": revision.model_dump(),
                "relationships": [
                    {
                        "source_id": revised["evidence_id"],
                        "target_id": proposal["evidence_id"],
                        "kind": "SUPERSEDES",
                        "evidence_id": flagged["evidence_id"],
                    }
                ],
            },
        )
        jobs = [h["action"] for h in job["history"]]
        cases = {
            "without receipt": initial,
            "same passage after restart": after,
            "different entry": other_entry,
            "changed passage digest": changed,
            "conflicting receipt": challenged,
        }
        expected = [
            "inspect source",
            "reuse receipt",
            "inspect source",
            "inspect source",
            "refer to reviewer",
        ]
        assert list(cases.values()) == expected
        pairs = [
            ("archive passage", source, "passage"),
            ("article DOI", article, "doi"),
            ("absent archive DOI", source, "doi"),
            ("disputed receipt", checked, "passage"),
            ("superseded interpretation", proposal, "passage"),
        ]
        answers = {
            label: post(second, "/answers", {"evidence_ids": [row["evidence_id"]], "field": field})
            for label, row, field in pairs
        }
        for label, row, field in pairs:
            for claim in answers[label]["claims"]:
                cited = get(second, "/evidence/" + claim["evidence_id"])
                assert cited["evidence_id"] == row["evidence_id"]
                assert claim["value"] == (
                    cited["text"][:600] if field == "passage" else cited[field]
                )
        assert [a["status"] for a in answers.values()] == [
            "source_reported",
            "source_reported",
            "insufficient_evidence",
            "review_required",
            "review_required",
        ]
        foreign = second.get(
            "/evidence/" + checked["evidence_id"], headers={"Authorization": "Bearer " + guest}
        )
        assert foreign.status_code == 404
        lineage = get(second, "/evidence/" + revised["evidence_id"] + "/relationships")
        status = get(second, "/status")
        records = [*rows.values(), checked, proposal, flagged, revised]
        catalogue = [
            {
                **compact(row),
                "title": row["title"],
                "revision": row["revision"],
                "entities": row["entities"],
                "supports": row["supports"],
                "doi": row["doi"],
                "digest": row["content_hash"],
                "campaign": row["campaign_id"],
                "excerpt": row["text"] if row["kind"] != "literature" else "",
            }
            for row in records
        ]
    return {
        "corpus_sha256": hashlib.sha256(raw).hexdigest(),
        "query": QUERY,
        "rankings": rankings,
        "simulation": cases,
        "job_history": jobs,
        "answers": answers,
        "revision_edges": lineage,
        "second_owner_status": foreign.status_code,
        "service_status": status,
        "catalogue": catalogue,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", required=True, type=Path, help="directory for JSON and HTML report"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = run(Path(tmp) / "experiment.db")
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "campaign.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    body = [
        "<!doctype html><html lang=en><meta charset=utf-8><title>PEAT archive review</title>",
        "<style>body{font:17px system-ui;max-width:70rem;margin:2rem auto;padding:0 1rem}"
        "summary{cursor:pointer;font-weight:600;padding:.6rem 0}pre{white-space:pre-wrap;"
        "overflow-wrap:anywhere;background:#f4f5f6;padding:1rem}li{margin:.4rem 0}</style>",
        "<h1>Archive review across two sessions</h1><p>Real public sources. All campaign "
        "receipts, decisions and interpretations in this exercise are simulated.</p><ul>",
    ]
    for case, decision in result["simulation"].items():
        body.append(f"<li>{html.escape(case)} &rarr; <strong>{html.escape(decision)}</strong></li>")
    body.append("</ul>")
    records = {row["evidence_id"]: row for row in result["catalogue"]}

    def record_link(eid):
        return f'<a href="#{eid}">{html.escape(records[eid]["source_id"])}</a>'

    body.append("<h2>What each answer can support</h2><ul>")
    for label, answer_row in result["answers"].items():
        values = [
            f"{html.escape(c['value'])} ({record_link(c['evidence_id'])})"
            for c in answer_row["claims"]
        ]
        shown = " ".join(values) or "No value recorded."
        body.append(
            f"<li><strong>{html.escape(label)}</strong> — {shown} "
            f"<em>{html.escape(answer_row['status'])}</em></li>"
        )
    body.append("</ul><h2>Interpretation history</h2><ul>")
    for edge in result["revision_edges"]:
        body.append(
            f"<li>{record_link(edge['source_id'])} {html.escape(edge['kind'])} "
            f"{record_link(edge['target_id'])}. Evidence {record_link(edge['evidence_id'])}</li>"
        )
    body.append(
        "</ul><h2>Evidence catalogue</h2><label>Filter records "
        "<input id=filter type=search></label><section id=records>"
    )
    for eid, row in records.items():
        ref = html.escape(row["source_url"], quote=True)
        link = f'<a href="{ref}">Original source</a>' if ref else "Simulated campaign record"
        supports = ", ".join(record_link(s) for s in row["supports"])
        body.append(
            f'<details id="{eid}"><summary>{html.escape(row["source_id"])} '
            f"· revision {row['revision']} · {html.escape(row['kind'])}</summary>"
            f"<p>{html.escape(row['title'])}</p><p>{html.escape(row['excerpt'])}</p>"
            f"<p>{link} · {html.escape(row['section'])} · "
            f"{html.escape(' '.join(row['entities']))}</p>"
            f"<p>{supports}</p><code>{eid}</code></details>"
        )
    body.append(
        "</section><script>const records=document.querySelectorAll('#records details');"
        "document.querySelector('#filter').oninput=e=>{for(const r of records)"
        "r.hidden=!r.textContent.toLowerCase().includes(e.target.value.toLowerCase())};"
        "function reveal(){const r=document.getElementById(location.hash.slice(1));"
        "if(r){r.hidden=false;r.open=true;r.scrollIntoView()}}"
        "window.addEventListener('hashchange',reveal);reveal()</script><h2>Audit detail</h2>"
    )
    for heading, value in [
        ("Ranked source IDs and citations", result["rankings"]),
        ("Extracted claims and abstentions", result["answers"]),
        ("Interpretation history and supporting records", result["revision_edges"]),
        ("Worker audit", result["job_history"]),
    ]:
        body.append(
            f"<details><summary>{heading}</summary><pre>"
            f"{html.escape(json.dumps(value, indent=2))}</pre></details>"
        )
    (args.out / "campaign.html").write_text("\n".join(body) + "\n", encoding="utf-8")
    print(json.dumps(result["simulation"], indent=2))
    print(args.out.resolve() / "campaign.html")


if __name__ == "__main__":
    main()
