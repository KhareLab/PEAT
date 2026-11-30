"""Tiny original XML fixtures; no external article text or network."""

import pytest
from designagent.wisdom.sources import parse_pmc


def xml(license_url="https://creativecommons.org/licenses/by/4.0/"):
    return f'''<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>
    <article-id pub-id-type="doi">10.1234/test</article-id>
    <title-group><article-title>Original <italic>fixture</italic></article-title></title-group>
    <permissions><license xlink:href="{license_url}"/></permissions>
    </article-meta></front><body><sec><title>Outer</title><p>Fixture paragraph.</p>
    <sec><title>Inner</title><p>Another original paragraph.</p></sec>
    </sec></body></article>'''.encode()


def test_licensed_full_text_retains_section_and_doi():
    records, manifest = parse_pmc(xml(), "PMC123")
    assert len(records) == manifest["passage_count"] == 2
    assert [e.section for e in records] == ["Outer", "Inner"]
    assert records[0].title == "Original fixture"
    assert all(e.kind == "literature" and e.access == "full_text" for e in records)
    assert records[0].doi == "10.1234/test"


def test_restricted_content_is_not_ingested():
    with pytest.raises(ValueError, match="restricted"):
        parse_pmc(xml("https://publisher.invalid/copyright"), "PMC123")


def test_unrelated_cc_reference_does_not_authorize_restricted_license():
    document = xml("https://creativecommons.org/licenses/by-nc/4.0/").replace(
        b"</permissions>",
        b'<copyright-holder xlink:href="https://creativecommons.org/licenses/by/4.0/"/>'
        b"</permissions>",
    )
    with pytest.raises(ValueError, match="restricted"):
        parse_pmc(document, "PMC123")


@pytest.mark.parametrize(
    "license_url",
    [
        "https://creativecommons.org/licenses/by/4.0/unrelated",
        "https://creativecommons.org/licenses/by/garbage",
        "https://creativecommons.org/licenses/by/4.0/?redirect=elsewhere",
    ],
)
def test_license_must_be_an_exact_supported_url(license_url):
    with pytest.raises(ValueError, match="restricted"):
        parse_pmc(xml(license_url), "PMC123")


@pytest.mark.parametrize("pmcid", ["../../etc/passwd", "http://localhost", "PMC1/evil"])
def test_source_identifier_cannot_be_a_url_or_path(pmcid):
    with pytest.raises(ValueError, match="PMCID"):
        parse_pmc(xml(), pmcid)


def test_entity_declarations_rejected():
    with pytest.raises(ValueError, match="entity"):
        parse_pmc(b'<!DOCTYPE x [<!ENTITY x "boom">]><article/>', "PMC123")
