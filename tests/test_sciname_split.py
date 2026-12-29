"""Splitting a scientific name into its name and authorship.

The expected pairs are what the GBIF name parser (``canonicalNameWithoutAuthorship()`` and
``authorshipComplete()``), which the Java ``VALIDATION_SCIENTIFICNAME_FOUND`` falls back on, gives
for the same strings. Hybrids and partial parses are split by the heuristic instead.
"""

import pytest

from bdq_qc.sciname.resolution import split_name_authorship

BOTANICAL = [
    ("Acacia dealbata Link", "Acacia dealbata", "Link"),
    ("Quercus alba L.", "Quercus alba", "L."),
    ("Rosa canina L., 1753", "Rosa canina", "L., 1753"),
    ("Poa annua var. reptans Hausskn.", "Poa annua var. reptans", "Hausskn."),
    ("Aus bus f. cus (L.) Kuntze", "Aus bus f. cus", "(L.) Kuntze"),
    (
        "Eucalyptus globulus subsp. bicostata (Maiden et al.) J.B.Kirkp.",
        "Eucalyptus globulus subsp. bicostata",
        "(Maiden et al.) J.B.Kirkp.",
    ),
    ("Abies alba Mill. ex Smith, 1800", "Abies alba", "Mill. ex Smith, 1800"),
    (
        "Abies alba (Mill. ex Smith, 1800) Jones ex Brown, 1900",
        "Abies alba",
        "(Mill. ex Smith, 1800) Jones ex Brown, 1900",
    ),
    ("Abies alba (Hook. & Arn.) Torr. & A.Gray", "Abies alba", "(Hook. & Arn.) Torr. & A.Gray"),
    ("Abies alba (Mill.) Bos ex Foo & Bar 1900", "Abies alba", "(Mill.) Bos ex Foo & Bar, 1900"),
    ("Boletus edulis Bull. ex Fr.", "Boletus edulis", "Bull. ex Fr."),
    ("Agaricus campestris L. : Fr.", "Agaricus campestris", "L. : Fr."),
    ("Amanita muscaria (L.) Lam.", "Amanita muscaria", "(L.) Lam."),
    ("Aus bus Blume ex Hassk.", "Aus bus", "Blume ex Hassk."),
    ("Aus bus Hook.f.", "Aus bus", "Hook.f."),
    ("Aus bus L.f.", "Aus bus", "L.f."),
    ("Aus bus (de Candolle) Smith", "Aus bus", "(de Candolle) Smith"),
    ("Aus bus van der Berg", "Aus bus", "van der Berg"),
]
ZOOLOGICAL = [
    ("Chicoreus palmarosae (Lamarck, 1822)", "Chicoreus palmarosae", "(Lamarck, 1822)"),
    ("Homo sapiens Linnaeus, 1758", "Homo sapiens", "Linnaeus, 1758"),
    ("Bufo bufo (Linnaeus, 1758)", "Bufo bufo", "(Linnaeus, 1758)"),
    ("Pseudacris regilla (Baird & Girard, 1852)", "Pseudacris regilla", "(Baird & Girard, 1852)"),
    ("Drosophila melanogaster Meigen, 1830", "Drosophila melanogaster", "Meigen, 1830"),
    ("Aus bus de Haan, 1850", "Aus bus", "de Haan, 1850"),
    ("Aus bus De Geer, 1778", "Aus bus", "De Geer, 1778"),
    ("Aus bus d'Orbigny, 1842", "Aus bus", "d'Orbigny, 1842"),
    ("Aus bus Müller, 1776", "Aus bus", "Müller, 1776"),
    ("Aus bus Linnæus, 1758", "Aus bus", "Linnæus, 1758"),
    ("Aus bus Sw. 1788", "Aus bus", "Sw., 1788"),
    ("Aus bus Smith, Jones & Brown, 1900", "Aus bus", "Smith, Jones & Brown, 1900"),
    ("Aus bus Smith et al.", "Aus bus", "Smith et al."),
    ("Aus bus cus Smith & Jones, 1900", "Aus bus cus", "Smith & Jones, 1900"),
    ("Aus bus cus (Smith & Jones, 1900) Brown", "Aus bus cus", "(Smith & Jones, 1900) Brown"),
    ("Aus bus ssp. cus Smith", "Aus bus cus", "Smith"),
    ("Aus (Bus) cus Smith, 1900", "Aus cus", "Smith, 1900"),
    ("Aus bus Smith, 1900 nom. illeg.", "Aus bus", "Smith, 1900"),
]
UNUSUAL = [
    ("Aus Smith, 1900", "Aus", "Smith, 1900"),
    ("Aus", "Aus", ""),
    ("Aus bus", "Aus bus", ""),
    ("Quercus robur subsp. robur", "Quercus robur subsp. robur", ""),
    ("Aus bus L. non Mill.", "Aus bus", "L."),
    ("Aus bus Mill. in Smith", "Aus bus", "Mill."),
    ("Aus bus (Linnaeus, 1758) sensu lato", "Aus bus", "(Linnaeus, 1758)"),
    # hybrids and partial parses are split by the heuristic
    ("Quercus × rosacea Bechst.", "Quercus × rosacea", "Bechst."),
    ("Felis catus Linnaeus, 1758 (domestic cat)", "Felis catus", "Linnaeus, 1758 (domestic cat)"),
]


@pytest.mark.parametrize(("text", "name", "authorship"), BOTANICAL + ZOOLOGICAL + UNUSUAL)
def test_split_matches_the_gbif_parser(text, name, authorship):
    assert split_name_authorship(text) == (name, authorship)
