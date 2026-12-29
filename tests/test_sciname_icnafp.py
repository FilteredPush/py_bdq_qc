"""The ICNafp authorship comparator and the choice between it and the ICZN comparator.

The expected match types are what the Java ``ICNafpAuthorNameComparator`` and
``authorNameComparatorFactory`` return for the same strings. The Java comparator also asks
IPNI whether two citations are the same author; pairs where that lookup changes the Java
answer (``A.Gray`` and ``Gray``) are not included.
"""

import pytest

from bdq_qc.sciname import authorship as a
from bdq_qc.sciname.name_usage import Usage
from bdq_qc.sciname.resolution import Taxon, _authorship_ok

ABBREVIATED = a.MATCH_SAMEBUTABBREVIATED
OMITTED = a.MATCH_EXORSANCTIONINGOMITTED


@pytest.mark.parametrize(
    ("authorship", "kingdom", "code"),
    [
        ("L.", "Plantae", "ICNafp"),
        ("Pers.", "fungi", "ICNafp"),
        ("Lamarck, 1822", "Animalia", "ICZN"),
        ("Planch. ex F.Muell.", None, "ICNafp"),
        ("(Pers. : Fr.) P.Kumm.", "Animalia", "ICNafp"),
        ("(Linnaeus, 1758)", None, "ICZN"),
        ("L.", None, "ICZN"),
        (None, None, "ICZN"),
    ],
)
def test_comparator_follows_kingdom_or_form(authorship, kingdom, code):
    assert a.comparator_code(authorship, kingdom) == code


@pytest.mark.parametrize(
    ("left", "right", "kingdom", "expected"),
    [
        ("L.", "L. (1753)", "Plantae", a.MATCH_EXACT),
        ("F.Muell.", "F.Muell., 1859", "Plantae", a.MATCH_EXACT),
        ("R.Br.", "R. Br.", "Plantae", a.MATCH_EXACT),
        ("Planch. ex F.Muell.", "F.Muell.", "Plantae", OMITTED),
        ("(Pers. : Fr.) P.Kumm.", "(Pers.) P.Kumm.", "Fungi", OMITTED),
        ("Hook. & Arn.", "Hook. et Arn.", "Plantae", ABBREVIATED),
        ("Lam.", "Lamarck", "Plantae", ABBREVIATED),
        ("Mill.", "Miller", "Plantae", ABBREVIATED),
        ("DC.", "de Candolle", "Plantae", ABBREVIATED),
        ("Benth.", "Bentham", "Plantae", ABBREVIATED),
        ("Sm.", "Smith", "Plantae", ABBREVIATED),
        ("Fr.", "Fries", "Fungi", ABBREVIATED),
        ("(Willd.) Sw.", "(Willd.) Swartz", "Plantae", ABBREVIATED),
        ("Müll.Arg.", "Muell.Arg.", "Plantae", ABBREVIATED),
        ("L.", "Lamarck", "Plantae", a.MATCH_STRONGDISSIMILAR),
        ("Vahl", "Willd.", "Plantae", a.MATCH_STRONGDISSIMILAR),
        ("Schltdl. & Cham.", "Cham. & Schltdl.", "Plantae", a.MATCH_STRONGDISSIMILAR),
        ("(L.) Kuntze", "L.) Kuntze", "Plantae", a.MATCH_PARENTHESIESDIFFER),
        ("(L.) Kuntze", "Kuntze", "Plantae", a.MATCH_PARTSDIFFER),
        ("Planch. ex F.Muell.", "Planch.", "Plantae", a.MATCH_PARTSDIFFER),
        ("Planch. ex F.Muell.", "", "Plantae", a.MATCH_PARTSDIFFER),
        ("Planch. ex F.Muell.", "F.Muell.", None, OMITTED),
    ],
)
def test_icnafp_matches_java(left, right, kingdom, expected):
    assert a.compare_for(left, right, kingdom).match_type == expected


def test_zoological_comparison_is_unchanged_for_animals():
    assert a.compare_for("(Linnaeus, 1758)", "Linnaeus, 1758", "Animalia").match_type == (
        a.MATCH_PARENTHESIESDIFFER
    )
    assert a.compare_for("L.", "L.", "Animalia").match_type == a.MATCH_EXACT


def test_botanical_taxon_accepts_an_authority_that_omits_the_ex_author():
    usage = Usage("Eucalyptus", "F.Muell.", "genus", "accepted", "g", "1", "1")
    plant = Taxon(scientific_name="Eucalyptus", authorship="Planch. ex F.Muell.", kingdom="Plantae")
    assert _authorship_ok(plant, usage, frozenset({OMITTED}))
