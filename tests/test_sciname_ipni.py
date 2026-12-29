"""IPNI author standard forms in the ICNafp comparator; expected values from the Java comparator.

The live service is never used: lookups are replaced, or the transport is a fake.
"""

import json

import pytest

from bdq_qc.ffdq.context import Response
from bdq_qc.providers.standard import default_providers_override
from bdq_qc.sciname import authorship, ipni

AUTHORS = {
    "A.Gray": ipni.IPNIAuthor("19574-1", "A.Gray", "Gray", "Asa"),
    "Gray": ipni.IPNIAuthor("19580-1", "Gray", "Gray", "Samuel Frederick"),
    "Desm.": ipni.IPNIAuthor("17965-1", "Desm.", "Desmazières", "John Baptiste Henri Joseph"),
    "Desmaz.": ipni.IPNIAuthor("17965-1", "Desmaz.", "Desmazières", "John Baptiste Henri Joseph"),
    "L.": ipni.IPNIAuthor("12345-1", "L.", "Linnaeus", "Carl"),
}


@pytest.fixture
def known_authors():
    ipni.set_lookup(AUTHORS.get)


def test_two_standard_forms_of_different_authors_are_dissimilar(known_authors):
    result = authorship.compare_icnafp("Torr. & A.Gray", "Torr. & Gray")
    assert result.match_type == authorship.MATCH_DISSIMILAR
    assert "A.Gray is A.Gray (Asa Gray, ipni:19574-1)" in result.remark
    assert "Gray is Gray (Samuel Frederick Gray, ipni:19580-1)" in result.remark


def test_a_standard_form_and_a_different_surname_are_dissimilar(known_authors):
    result = authorship.compare_icnafp("Desm.", "Desmarest")
    assert result.match_type == authorship.MATCH_DISSIMILAR
    assert result.remark.startswith("Different authors by IPNI standard forms: Desm. is")


def test_two_standard_forms_of_one_author_are_the_same_abbreviated(known_authors):
    assert authorship.compare_icnafp("Desm.", "Desmaz.") == authorship.Comparison(
        authorship.MATCH_SAMEBUTABBREVIATED, authorship.similarity_of_author("Desm.", "Desmaz.")
    )


def test_a_standard_form_and_the_authors_surname_agree(known_authors):
    assert authorship.ipni_same_author("L.", "Linnaeus") is True
    assert authorship.ipni_same_author("L.", "Lamarck") is False
    assert authorship.ipni_same_author("Desm.", "Desmazières") is True


def test_a_citation_unknown_to_ipni_is_not_decided(known_authors):
    assert authorship.ipni_same_author("Xyz.", "Xyzzy") is None
    assert authorship.same_authors_botanical("Xyz.", "Xyzzy") is True
    assert authorship.same_authors_botanical("Abc.", "Xyzzy") is False


def test_without_ipni_the_offline_rules_decide():
    ipni.set_lookup(lambda form: None)
    result = authorship.compare_icnafp("Torr. & A.Gray", "Torr. & Gray")
    assert result.match_type == authorship.MATCH_SAMEBUTABBREVIATED
    assert result.remark == ""


def _fake(responses):
    def transport(request, timeout):
        return responses(request)

    return transport


def _search_result(*authors):
    return Response(200, json.dumps({"results": list(authors)}))


def test_lookup_reads_the_ipni_search_and_matches_the_standard_form_exactly(monkeypatch):
    monkeypatch.setenv(ipni.ENABLED_VARIABLE, "true")
    seen = []

    def answer(request):
        seen.append(dict(request.params))
        return _search_result(
            {"id": "1-1", "standardForm": "Gray, J.", "surname": "Gray", "forename": "J"},
            {"id": "19574-1", "standardForm": "A.Gray", "surname": "Gray", "forename": "Asa"},
        )

    with default_providers_override(transport=_fake(answer)):
        found = ipni.lookup_standard_form("A. Gray")
        assert ipni.lookup_standard_form("A. Gray") == found
    assert found == ipni.IPNIAuthor("19574-1", "A.Gray", "Gray", "Asa")
    assert seen == [{"perPage": "10", "f": "f_author", "q": "author std:A.Gray"}]


def test_lookup_is_none_when_ipni_fails_or_does_not_know_the_form(monkeypatch):
    monkeypatch.setenv(ipni.ENABLED_VARIABLE, "true")
    with default_providers_override(transport=_fake(lambda request: Response(403, "denied"))):
        assert ipni.lookup_standard_form("Desm.") is None
    with default_providers_override(transport=_fake(lambda request: _search_result())):
        assert ipni.lookup_standard_form("Nobody.") is None
    with default_providers_override(transport=_fake(lambda request: Response(200, "not json"))):
        assert ipni.lookup_standard_form("Desm.") is None

    def down(request, timeout):
        raise OSError("no network")

    with default_providers_override(transport=down, retries=0):
        assert ipni.lookup_standard_form("Desm.") is None


def test_lookup_ignores_text_that_is_not_a_standard_form(monkeypatch):
    monkeypatch.setenv(ipni.ENABLED_VARIABLE, "true")

    def refuse(request):
        raise AssertionError("must not be asked")

    with default_providers_override(transport=_fake(refuse)):
        assert ipni.lookup_standard_form("") is None
        assert ipni.lookup_standard_form("1822") is None
        assert ipni.lookup_standard_form("a;b") is None


def test_a_disabled_lookup_asks_nobody(monkeypatch):
    monkeypatch.setenv(ipni.ENABLED_VARIABLE, "false")
    assert ipni.lookup_standard_form("Desm.") is None

