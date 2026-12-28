"""VALIDATION_POLYNOMIAL_CONSISTENT (Step 10).

Port of ``DwCSciNameDQ.validationPolynomialConsistent`` in sci_name_qc, including its
use of the GBIF name parser (see :mod:`bdq_qc.sciname.parser`).
"""

import re
import warnings
from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    DQResponse,
    ResultState,
    is_empty,
    validation,
)
from bdq_qc.sciname import parser

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"

_TWO_OR_THREE_WORDS = re.compile(r"[A-Z][a-z]+ [a-z]+( [a-z]){0,1}")
_THREE_WORDS = re.compile(r"[A-Z][a-z]+ [a-z]+ [a-z]")


def _compliant(comment: str) -> DQResponse[ComplianceValue]:
    return DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT, comment)


def _not_compliant(comment: str) -> DQResponse[ComplianceValue]:
    return DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT, comment)


def _spliced_fullmatch(prefix: str, epithet: str, suffix: str, text: str) -> bool:
    # Java splices the epithet unescaped into the pattern, so it acts as a regular expression.
    try:
        with warnings.catch_warnings():
            # Python 3.10 only warns about inline flags that are not at the start; later
            # versions (and Java's semantics here) reject them
            warnings.simplefilter("error", DeprecationWarning)
            pattern = re.compile(parser.translate_regex(prefix + epithet + suffix), re.ASCII)
    except (re.error, DeprecationWarning) as error:
        raise ValueError(f"epithet {epithet!r} is not a valid regular expression") from error
    return pattern.fullmatch(text) is not None


@validation(
    label="VALIDATION_POLYNOMIAL_CONSISTENT",
    guid="17f03f1f-f74d-40c0-8071-2927cfc9487b",
    version=_VERSION.format(guid="17f03f1f-f74d-40c0-8071-2927cfc9487b"),
    specification=(
        "INTERNAL_PREREQUISITES_NOT_MET if dwc:scientificName is bdqval:Empty, or all of "
        "dwc:genericName, dwc:specificEpithet and dwc:infraspecificEpithet are bdqval:Empty; "
        "COMPLIANT if the polynomial, as represented in dwc:scientificName, is consistent with "
        "bdqval:NotEmpty values of dwc:genericName, dwc:specificEpithet, "
        "dwc:infraspecificEpithet; otherwise NOT_COMPLIANT."
    ),
)
def validation_polynomial_consistent(
    scientific_name: Annotated[str | None, ActedUpon("dwc:scientificName")],
    generic_name: Annotated[str | None, ActedUpon("dwc:genericName")],
    specific_epithet: Annotated[str | None, ActedUpon("dwc:specificEpithet")],
    infraspecific_epithet: Annotated[str | None, ActedUpon("dwc:infraspecificEpithet")],
) -> DQResponse[ComplianceValue]:
    if scientific_name is None or is_empty(scientific_name):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "No value was provided for dwc:scientificName.",
        )
    if (
        (generic_name is None or is_empty(generic_name))
        and (specific_epithet is None or is_empty(specific_epithet))
        and (infraspecific_epithet is None or is_empty(infraspecific_epithet))
    ):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "No value was provided for any of dwc:genericName, dwc:specificEpithet, "
            "or dwc:infraspecificEpithet.",
        )
    name = scientific_name
    genus = generic_name or ""
    species = specific_epithet or ""
    infra = infraspecific_epithet or ""
    with_space = name + " "
    if name == genus + " " + species + " " + infra:
        return _compliant(
            "Exact match of scientificName to genericName+specificEpithet+infraspecificEpithet."
        )
    if name == genus and is_empty(species) and is_empty(infra):
        return _compliant("Exact match of scientificName to genericName.")
    if is_empty(infra) and name == genus + " " + species:
        return _compliant("Exact match of scientificName to genericName+specificEpithet.")
    if not is_empty(genus) and not with_space.startswith(genus + " "):
        return _not_compliant("Provided dwc:scientificName does not start with genericName")
    if (
        not is_empty(species)
        and _TWO_OR_THREE_WORDS.fullmatch(name)
        and not _spliced_fullmatch("[A-Z][a-z]+ ", species, " ([a-z]+ ){0,1}", with_space)
    ):
        return _not_compliant(
            f"Provided dwc:scientificName does not contain the specificEpithet [{species}]"
        )
    if (
        not is_empty(infra)
        and _THREE_WORDS.fullmatch(name)
        and not _spliced_fullmatch("[A-Z][a-z]+ [a-z]+ ", infra, "", with_space)
    ):
        return _not_compliant(
            f"Provided dwc:scientificName does not contain the specificEpithet [{species}]"
        )
    return _from_parse(name, genus, species, infra)


def _from_parse(name: str, genus: str, species: str, infra: str) -> DQResponse[ComplianceValue]:
    try:
        parsed = parser.parse(name)
    except parser.UnparsableName:
        # The Java implementation only logs this and returns no state and no value.
        return _not_compliant("Unable to parse dwc:scientificName.")
    parse_genus = parsed.genus or ""
    parse_specific = parsed.specific or ""
    parse_infra = parsed.infraspecific or ""
    uninomial = parsed.uninomial
    if parsed.rank == "UNRANKED" and uninomial and not is_empty(uninomial):
        if uninomial == name and uninomial == genus and is_empty(species) and is_empty(infra):
            return _compliant("Parsed uninomial matches generic name.")
        if (
            uninomial == name
            and uninomial == genus
            and (not is_empty(species) or not is_empty(infra))
        ):
            return _not_compliant(
                "Parsed uninomial matches generic name, but specific or infraspecific epithet "
                "are populated."
            )
        if (
            name.startswith(uninomial)
            and uninomial == genus
            and is_empty(species)
            and is_empty(infra)
        ):
            return _compliant(
                "Parsed uninomial matches generic name, scientific name contains unparsed text"
            )
        if uninomial != genus:
            return _not_compliant(
                "Uninomial parsed out of dwc:scientificName does not match dwc:genericName."
            )
    if not is_empty(genus) and parse_genus != genus:
        return _not_compliant(
            "Genus parsed out of dwc:scientificName does not match dwc:genericName."
        )
    if not is_empty(species) and parse_specific != species:
        return _not_compliant(
            "Specific Epithet parsed out of dwc:scientificName does not match dwc:specificEpithet."
        )
    if not is_empty(infra) and parse_infra != infra:
        return _not_compliant(
            "Infraspecific Epithet parsed out of dwc:scientificName does not match "
            "dwc:infraspecificEpithet."
        )
    if parse_genus == genus and parse_specific == species and parse_infra == infra:
        return _compliant(
            "The values of dwc:genericName, specificEpithet, and infraspecificEpithet are "
            "pasrsed out of dwc:scientificName in their expected positions."
        )
    if genus == "" and parse_specific == species and parse_infra == infra:
        return _compliant(
            "The value of genericName is empty while the values of specificEpithet, and "
            "infraspecificEpithet are pasrsed out of dwc:scientificName in their expected "
            "positions."
        )
    if (
        (parse_genus == genus or genus == "")
        and (parse_specific == species or species == "")
        and (parse_infra == infra or infra == "")
    ):
        return _compliant(
            "The values of genericName, specificEpithet, and infraspecificEpithet are empty or "
            "match values pasrsed out of dwc:scientificName in their expected positions."
        )
    return DQResponse(ResultState.RUN_HAS_RESULT, None, "")
