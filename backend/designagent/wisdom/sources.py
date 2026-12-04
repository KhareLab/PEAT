"""Opt-in licensed Europe PMC JATS ingestion; no network is needed by the demo."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from .engine import Engine, Evidence

MAX_BYTES = 20_000_000


def parse_pmc(xml: bytes, pmcid: str) -> tuple[list[Evidence], dict]:
    """Extract body paragraphs only after an explicit supported reuse license.

    The fixed URL downloader resolves access failures separately from stored evidence.
    No abstract is silently substituted for full text.
    """
    if re.fullmatch(r"PMC[0-9]+", pmcid) is None:
        raise ValueError("expected a PMCID such as PMC8586995")
    if len(xml) > MAX_BYTES or b"<!ENTITY" in xml.upper():
        raise ValueError("oversized XML or entity declarations are not accepted")
    root = ET.fromstring(xml)
    permissions = root.find(".//article-meta/permissions")
    licenses = []
    if permissions is not None:
        for node in permissions.findall("license"):
            href = node.get("{http://www.w3.org/1999/xlink}href", "")
            licenses.append(href.replace("http://", "https://"))
    license_url = next(
        (
            url
            for url in licenses
            if re.fullmatch(
                r"https://creativecommons\.org/(?:licenses/(?:by|by-sa)/[1-4]\.0|publicdomain/zero/1\.0)/?",
                url,
            )
        ),
        None,
    )
    if license_url is None:
        raise ValueError("restricted: no explicit supported CC BY, CC BY-SA or CC0 license URL")
    title = " ".join(root.findtext(".//article-title", default=pmcid).split())
    title_node = root.find(".//article-title")
    if title_node is not None:
        title = " ".join("".join(title_node.itertext()).split())
    doi = next(
        (
            n.text or ""
            for n in root.findall(".//article-meta/article-id")
            if n.get("pub-id-type") == "doi"
        ),
        "",
    )
    records = []
    body = root.find("body")
    if body is None:
        raise ValueError("retrieval_failure: article has no full-text body")

    # Walk recursively so nested section paragraphs retain the closest section title.
    def walk(node: ET.Element, section: str = "Body") -> None:
        if node.tag == "sec":
            heading = node.find("title")
            if heading is not None:
                section = " ".join("".join(heading.itertext()).split())
        if node.tag == "p":
            text = " ".join("".join(node.itertext()).split())
            if text:
                records.append(
                    Evidence(
                        source_id=f"{pmcid}:body:{len(records) + 1}",
                        title=title,
                        text=text,
                        kind="literature",
                        section=section,
                        doi=doi,
                        source_url=f"https://europepmc.org/articles/{pmcid}",
                        access="full_text",
                        context={
                            "license_url": license_url,
                            "pmcid": pmcid,
                            "source_format": "JATS XML",
                            "doi_status": "present" if doi else "no_doi",
                        },
                        entities=(pmcid,),
                    )
                )
            return
        for child in node:
            walk(child, section)

    walk(body)
    if not records:
        raise ValueError("retrieval_failure: no body passages found")
    return records, {
        "pmcid": pmcid,
        "doi": doi,
        "doi_status": "present" if doi else "no_doi",
        "access": "full_text",
        "license_url": license_url,
        "title": title,
        "xml_sha256": hashlib.sha256(xml).hexdigest(),
        "passage_count": len(records),
        "source_url": f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML",
    }


def ingest_pmc(engine: Engine, pmcid: str) -> dict:
    if re.fullmatch(r"PMC[0-9]+", pmcid) is None:
        raise ValueError("expected a PMCID")
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
    request = urllib.request.Request(url, headers={"User-Agent": "PEAT-Wisdom-Prototype/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            xml = response.read(MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"pmcid": pmcid, "access": "retrieval_failure", "error": str(exc)}
    try:
        records, manifest = parse_pmc(xml, pmcid)
    except (ValueError, ET.ParseError) as exc:
        status = "restricted" if str(exc).startswith("restricted:") else "retrieval_failure"
        return {"pmcid": pmcid, "access": status, "error": str(exc)}
    ids = [engine.ingest_evidence(record)["evidence_id"] for record in records]
    return {**manifest, "evidence_ids": ids, "transaction_scope": "one passage per transaction"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pmcid")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--owner", required=True, help="trusted local operator scope")
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    with Engine(args.db, args.owner) as engine:
        result = ingest_pmc(engine, args.pmcid)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "evidence_ids"}, indent=2))
    if result["access"] != "full_text":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
