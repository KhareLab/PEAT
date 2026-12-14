"""Acquire a bounded benign structural-metadata corpus; verify the frozen snapshot offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from designagent.wisdom.engine import Evidence  # noqa: E402

DEFAULT = ROOT / "docs/research/wisdom-phase2"
PDB_IDS = ("1UBQ", "1D3Z", "1EMA", "1GFL", "2Y0G", "2H5Q")
PMC_SELECTION = {"PMC2803126": (11, 23, 36), "PMC9825554": (25, 36, 56)}
MAX_BYTES = 5_000_000


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def pdb_records(data: dict, accession: str) -> list[dict]:
    """Normalize only archive metadata; never download coordinates or sequences."""
    if accession not in PDB_IDS or data.get("rcsb_id") != accession:
        raise ValueError("PDB response does not match the bounded accession allowlist")
    title = data["struct"]["title"]
    if not re.search(r"ubiquitin|fluorescent|mcherry", title, re.I):
        raise ValueError("entry title is outside the benign inclusion rule")
    family = "ubiquitin" if "ubiquitin" in title.lower() else "fluorescent_protein"
    info, history = data["rcsb_entry_info"], data["rcsb_accession_info"]
    methods = ", ".join(item["method"] for item in data["exptl"])
    resolution = info.get("resolution_combined")
    resolution_text = (
        ", ".join(str(v) for v in resolution) + " angstrom"
        if resolution
        else "not reported in resolution_combined"
    )
    citation = data.get("rcsb_primary_citation", {})
    facts = {
        "summary": f"PDB entry {accession}: {title}. Archive structure determination methodology: "
        f"{info['structure_determination_methodology']}.",
        "method": f"PDB {accession} experimental method: {methods}. "
        f"Reported resolution: {resolution_text}.",
        "contents": f"PDB {accession} deposited model count: {info['deposited_model_count']}. "
        f"Polymer entity count: {info['polymer_entity_count']}. "
        "Deposited polymer entity instance count: "
        f"{info['deposited_polymer_entity_instance_count']}.",
        "history": f"PDB {accession} initial release: {history['initial_release_date'][:10]}. "
        f"Latest archive revision: {history['revision_date'][:10]}. "
        f"Entry version: {history['major_revision']}.{history['minor_revision']}.",
        "citation": f"PDB {accession} primary citation PubMed identifier: "
        f"{citation.get('pdbx_database_id_PubMed', 'not reported')}; "
        f"publication DOI: {citation.get('pdbx_database_id_DOI', 'not reported')}; "
        f"publication year: {citation.get('year', 'not reported')}.",
    }
    records = []
    for section, text in facts.items():
        records.append(
            Evidence(
                source_id=f"PDB:{accession}:{section}",
                title=title,
                text=text,
                kind="annotation",
                section=section,
                source_url=f"https://data.rcsb.org/rest/v1/core/entry/{accession}",
                access="not_applicable",
                entities=(accession, f"PDB:{accession}"),
                context={
                    "family": family,
                    "accession": accession,
                    "provider": "RCSB PDB",
                    "license": "CC0-1.0",
                    "rights_url": "https://www.wwpdb.org/about/usage-policies",
                    "normalization": "deterministic metadata rendering; not a direct quotation",
                },
            ).model_dump(mode="json")
        )
    return records


def literature_records(xml: bytes, pmcid: str) -> tuple[list[dict], dict]:
    if pmcid not in PMC_SELECTION or len(xml) > MAX_BYTES or b"<!ENTITY" in xml.upper():
        raise ValueError("unsupported source or unsafe XML")
    root = ET.fromstring(xml)
    permissions = root.find(".//article-meta/permissions")
    if permissions is None:
        raise ValueError("no article rights declaration")
    licenses = permissions.findall("license")
    declaration = " ".join("".join(permissions.itertext()).split())
    license_declaration = " ".join(" ".join("".join(n.itertext()).split()) for n in licenses)
    urls = [
        value
        for license_node in licenses
        for n in license_node.iter()
        for key, value in n.attrib.items()
        if key.endswith("href")
    ]
    license_url = next(
        (
            u
            for u in urls
            if re.fullmatch(r"https?://creativecommons\.org/licenses/by/[1-4]\.0/?", u)
        ),
        "",
    )
    explicit_unversioned = (
        license_declaration == "This is an open-access article distributed under the terms of the "
        "Creative Commons Attribution Licence, which permits unrestricted use, distribution, "
        "and reproduction in any medium, provided the original authors and source are cited."
    )
    if not license_url and not explicit_unversioned:
        raise ValueError("no explicit unrestricted attribution rights")
    rights = "CC-BY (version not stated in XML)" if not license_url else "CC-BY"
    title = " ".join("".join(root.find(".//article-title").itertext()).split())
    authors = [
        (n.findtext("given-names", "") + " " + n.findtext("surname", "")).strip()
        for n in root.findall('.//article-meta/contrib-group/contrib[@contrib-type="author"]/name')
    ]
    doi = next(
        (
            n.text or ""
            for n in root.findall(".//article-meta/article-id")
            if n.get("pub-id-type") == "doi"
        ),
        "",
    )
    paragraphs = root.findall(".//body//p")
    parents = {child: parent for parent in root.iter() for child in parent}
    records = []
    for index in PMC_SELECTION[pmcid]:
        text = " ".join("".join(paragraphs[index].itertext()).split())
        # Frozen selectors are reviewed metadata/validation discussion, not protocols.
        if not 40 <= len(text) <= 4000:
            raise ValueError("selected paragraph changed outside the reviewed size bounds")
        node, section = paragraphs[index], "Body"
        while node in parents:
            node = parents[node]
            heading = node.find("title") if node.tag == "sec" else None
            if heading is not None:
                section = " ".join("".join(heading.itertext()).split())
                break
        records.append(
            Evidence(
                source_id=f"{pmcid}:body:{index}",
                title=title,
                text=text,
                kind="literature",
                section=section,
                source_url=f"https://europepmc.org/articles/{pmcid}",
                doi=doi,
                access="full_text",
                entities=(pmcid,),
                context={
                    "family": "archive_validation",
                    "license": rights,
                    "license_url": license_url,
                    "source_format": "JATS XML",
                    "paragraph_sha256": digest(text.encode("utf-8")),
                    "authors": authors,
                    "rights_declaration": declaration,
                    "paragraph_index": index,
                    "paragraph_index_base": 0,
                    "selection": "manually reviewed fixed paragraph selector",
                },
            ).model_dump(mode="json")
        )
    return records, {
        "rights": rights,
        "license_url": license_url,
        "rights_declaration": declaration,
        "doi": doi,
        "title": title,
        "authors": authors,
        "selected_paragraphs": list(PMC_SELECTION[pmcid]),
    }


def acquire(output: Path, cache: Path | None = None) -> None:
    if (output / "corpus.json").exists():
        raise ValueError("refusing to overwrite a frozen corpus; use a fresh output directory")
    output.mkdir(parents=True, exist_ok=True)
    records, attempts = [], []
    sources = [(f"PDB:{p}", f"https://data.rcsb.org/rest/v1/core/entry/{p}") for p in PDB_IDS]
    sources += [
        (p, f"https://www.ebi.ac.uk/europepmc/webservices/rest/{p}/fullTextXML?format=xml")
        for p in PMC_SELECTION
    ]
    for source, url in sources:
        attempt = {
            "source": source,
            "url": url,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            cached = cache / f"{source}.xml" if cache and source.startswith("PMC") else None
            if cached and cached.exists():
                payload = cached.read_bytes()
                attempt["transport"] = (
                    "local acquisition cache from earlier live request in this mission"
                )
            else:
                request = urllib.request.Request(
                    url, headers={"User-Agent": "PEAT-Wisdom-Phase2/0.1"}
                )
                with urllib.request.urlopen(request, timeout=20) as response:
                    payload = response.read(MAX_BYTES + 1)
                    attempt["http_status"] = response.status
                attempt["transport"] = "HTTPS GET"
            if len(payload) > MAX_BYTES:
                raise ValueError("source exceeds size bound")
            attempt["response_sha256"] = digest(payload)
            if source.startswith("PDB:"):
                new = pdb_records(json.loads(payload), source[4:])
                attempt["rights"] = "CC0-1.0; wwPDB archive usage policy"
            else:
                new, metadata = literature_records(payload, source)
                attempt.update(metadata)
            attempt.update(status="included", passage_count=len(new))
            records.extend(new)
        except Exception as exc:
            attempt.update(
                status="retrieval_or_validation_failure", error=f"{type(exc).__name__}: {exc}"
            )
        attempts.append(attempt)
        write_json(output / "acquisition-attempts.json", attempts)
    if len(records) != len(PDB_IDS) * 5 + sum(map(len, PMC_SELECTION.values())):
        raise ValueError("incomplete acquisition: attempts saved; frozen corpus not written")
    write_json(output / "corpus.json", records)
    edges = []
    for p in PDB_IDS:
        for section in ("method", "contents", "history", "citation"):
            sid = f"PDB:{p}:{section}"
            edges.append(
                {
                    "source_id": sid,
                    "target_id": f"PDB:{p}:summary",
                    "kind": "REFERENCES",
                    "evidence_id": sid,
                }
            )
    write_json(output / "relationships.json", edges)
    print(
        json.dumps(
            {
                "passages": len(records),
                "source_documents": len(sources),
                "relationships": len(edges),
            }
        )
    )


def verify(folder: Path) -> dict:
    ledger = json.loads((folder / "freeze.json").read_text(encoding="utf-8"))
    for name, expected in ledger["sha256"].items():
        if digest((folder / name).read_bytes()) != expected:
            raise ValueError(f"frozen file hash mismatch: {name}")
    corpus = json.loads((folder / "corpus.json").read_text(encoding="utf-8"))
    ids = {Evidence(**row).source_id for row in corpus}
    if len(ids) != len(corpus):
        raise ValueError("duplicate source identifiers")
    questions = json.loads((folder / "questions.json").read_text(encoding="utf-8"))
    if len({q["id"] for q in questions}) != len(questions):
        raise ValueError("duplicate query identifiers")
    for question in questions:
        if question["split"] not in {"dev", "test"} or not set(question["relevant"]) <= ids:
            raise ValueError(f"invalid relevance label: {question['id']}")
    for edge in json.loads((folder / "relationships.json").read_text(encoding="utf-8")):
        if any(edge[k] not in ids for k in ("source_id", "target_id", "evidence_id")):
            raise ValueError("dangling corpus relationship")
    return {
        "verified": True,
        "passages": len(corpus),
        "questions": len(questions),
        "dev": sum(q["split"] == "dev" for q in questions),
        "test": sum(q["split"] == "test" for q in questions),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acquire", action="store_true", help="explicit network acquisition")
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--cache", type=Path, help="optional already-fetched XML acquisition cache")
    args = parser.parse_args()
    if args.acquire:
        acquire(args.output, args.cache)
    else:
        print(json.dumps(verify(args.output), indent=2))


if __name__ == "__main__":
    main()
