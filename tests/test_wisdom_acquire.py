"""Acquisition normalization and rights checks; no network or retrieval tuning."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("wisdom_acquire", ROOT / "scripts/wisdom_acquire.py")
acquire = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acquire)


def document(license_url="https://creativecommons.org/licenses/by/4.0/"):
    paragraphs = "<p>Original test paragraph about benign archive metadata and provenance.</p>" * 57
    return f'''<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>
    <article-id pub-id-type="doi">10.1234/test</article-id><title-group>
    <article-title>Original archive fixture</article-title></title-group><contrib-group>
    <contrib contrib-type="author"><name><surname>Reviewer</surname><given-names>Test</given-names>
    </name></contrib></contrib-group><permissions><license xlink:href="{license_url}"/>
    </permissions></article-meta></front><body><sec><title>Archive metadata</title>
    {paragraphs}</sec></body></article>'''.encode()


def test_licensed_selection_preserves_author_section_and_locator():
    records, metadata = acquire.literature_records(document(), "PMC9825554")
    assert len(records) == 3
    assert records[0]["section"] == "Archive metadata"
    assert records[0]["context"]["paragraph_index"] == 25
    assert records[0]["context"]["authors"] == ["Test Reviewer"]
    assert records[0]["doi"] == metadata["doi"] == "10.1234/test"


@pytest.mark.parametrize(
    "license_url",
    [
        "https://creativecommons.org/licenses/by-nc/4.0/",
        "https://creativecommons.org/licenses/by/4.0/unrelated",
        "https://example.invalid/copyright",
    ],
)
def test_restricted_or_malformed_license_is_not_authorized(license_url):
    with pytest.raises(ValueError, match="rights"):
        acquire.literature_records(document(license_url), "PMC9825554")


def test_unrelated_copyright_link_does_not_authorize_license():
    xml = document("https://example.invalid/copyright").replace(
        b"</permissions>",
        b'<copyright-holder xlink:href="https://creativecommons.org/licenses/by/4.0/"/>'
        b"</permissions>",
    )
    with pytest.raises(ValueError, match="rights"):
        acquire.literature_records(xml, "PMC9825554")


def test_nmr_absent_resolution_is_not_rendered_as_zero():
    payload = {
        "rcsb_id": "1D3Z",
        "struct": {"title": "UBIQUITIN NMR STRUCTURE"},
        "exptl": [{"method": "SOLUTION NMR"}],
        "rcsb_entry_info": {
            "structure_determination_methodology": "experimental",
            "deposited_model_count": 10,
            "polymer_entity_count": 1,
            "deposited_polymer_entity_instance_count": 1,
        },
        "rcsb_accession_info": {
            "initial_release_date": "2000-01-01",
            "revision_date": "2001-01-01",
            "major_revision": 1,
            "minor_revision": 0,
        },
    }
    rows = acquire.pdb_records(payload, "1D3Z")
    assert "not reported" in rows[1]["text"]
    assert "10" in rows[2]["text"]
    changed = copy.deepcopy(payload)
    changed["rcsb_id"] = "9ZZZ"
    with pytest.raises(ValueError, match="allowlist"):
        acquire.pdb_records(changed, "1D3Z")


def test_entity_declarations_and_unselected_sources_rejected():
    with pytest.raises(ValueError, match="unsafe XML"):
        acquire.literature_records(b'<!ENTITY unsafe "x">', "PMC9825554")
    with pytest.raises(ValueError, match="unsupported source"):
        acquire.literature_records(document(), "PMC1")


def test_frozen_snapshot_and_labels_verify_offline():
    result = acquire.verify(acquire.DEFAULT)
    assert result == {"verified": True, "passages": 36, "questions": 36, "dev": 12, "test": 24}
    records = json.loads((acquire.DEFAULT / "corpus.json").read_text(encoding="utf-8"))
    assert {r["context"]["family"] for r in records} == {
        "ubiquitin",
        "fluorescent_protein",
        "archive_validation",
    }


def test_frozen_tampering_is_detected(tmp_path):
    (tmp_path / "freeze.json").write_text(json.dumps({"sha256": {"corpus.json": "wrong"}}))
    (tmp_path / "corpus.json").write_text("[]")
    with pytest.raises(ValueError, match="hash mismatch"):
        acquire.verify(tmp_path)
