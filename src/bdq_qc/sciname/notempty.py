"""The NotEmpty Tests of the NAME domain (Step 10).

Each single-term Test is a thin function over
:func:`bdq_qc.metadata.notempty.validate_not_empty`, as the Java ``DwCSciNameDQ``
is over ``SciNameUtils.isEmpty`` (U+0000 to U+0020 only is Empty).
"""

from typing import Annotated

from bdq_qc.ffdq import ActedUpon, ComplianceValue, DQResponse, ResultState, is_empty, validation
from bdq_qc.metadata.notempty import validate_not_empty

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"


@validation(
    label="VALIDATION_SCIENTIFICNAME_NOTEMPTY",
    guid="7c4b9498-a8d9-4ebb-85f1-9f200c788595",
    version=_VERSION.format(guid="7c4b9498-a8d9-4ebb-85f1-9f200c788595"),
    specification="COMPLIANT if dwc:scientificName is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_scientificname_notempty(
    scientific_name: Annotated[str | None, ActedUpon("dwc:scientificName")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(scientific_name, "dwc:scientificName")


@validation(
    label="VALIDATION_SCIENTIFICNAMEID_NOTEMPTY",
    guid="401bf207-9a55-4dff-88a5-abcd58ad97fa",
    version=_VERSION.format(guid="401bf207-9a55-4dff-88a5-abcd58ad97fa"),
    specification="COMPLIANT if dwc:scientificNameID is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_scientificnameid_notempty(
    scientific_name_id: Annotated[str | None, ActedUpon("dwc:scientificNameID")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(scientific_name_id, "dwc:scientificNameID")


@validation(
    label="VALIDATION_TAXONRANK_NOTEMPTY",
    guid="14da5b87-8304-4b2b-911d-117e3c29e890",
    version=_VERSION.format(guid="14da5b87-8304-4b2b-911d-117e3c29e890"),
    specification="COMPLIANT if dwc:taxonRank is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_taxonrank_notempty(
    taxon_rank: Annotated[str | None, ActedUpon("dwc:taxonRank")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(taxon_rank, "dwc:taxonRank")


@validation(
    label="VALIDATION_KINGDOM_NOTEMPTY",
    guid="36ed36c9-b1a7-40b2-b5e2-0d012e772098",
    version=_VERSION.format(guid="36ed36c9-b1a7-40b2-b5e2-0d012e772098"),
    specification="COMPLIANT if dwc:kingdom is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_kingdom_notempty(
    kingdom: Annotated[str | None, ActedUpon("dwc:kingdom")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(kingdom, "dwc:kingdom")


@validation(
    label="VALIDATION_SCIENTIFICNAMEAUTHORSHIP_NOTEMPTY",
    guid="49f1d386-5bed-43ae-bd43-deabf7df64fc",
    version=_VERSION.format(guid="49f1d386-5bed-43ae-bd43-deabf7df64fc"),
    specification=(
        "COMPLIANT if dwc:scientificNameAuthorship is bdqval:NotEmpty; otherwise NOT_COMPLIANT"
    ),
)
def validation_scientificnameauthorship_notempty(
    scientific_name_authorship: Annotated[str | None, ActedUpon("dwc:scientificNameAuthorship")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(scientific_name_authorship, "dwc:scientificNameAuthorship")


@validation(
    label="VALIDATION_NAMEPUBLISHEDINYEAR_NOTEMPTY",
    guid="ff59f77d-71e9-4eb1-aac9-8bd05c50ff70",
    version=_VERSION.format(guid="ff59f77d-71e9-4eb1-aac9-8bd05c50ff70"),
    specification=(
        "COMPLIANT if dwc:namePublishedInYear is bdqval:NotEmpty; otherwise NOT_COMPLIANT"
    ),
)
def validation_namepublishedinyear_notempty(
    name_published_in_year: Annotated[str | None, ActedUpon("dwc:namePublishedInYear")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(name_published_in_year, "dwc:namePublishedInYear")


@validation(
    label="VALIDATION_TAXON_NOTEMPTY",
    guid="06851339-843f-4a43-8422-4e61b9a00e75",
    version=_VERSION.format(guid="06851339-843f-4a43-8422-4e61b9a00e75"),
    specification=(
        "COMPLIANT if at least one term needed to determine the taxon of the entity exists "
        "and is bdqval:NotEmpty; otherwise NOT_COMPLIANT"
    ),
)
def validation_taxon_notempty(
    taxon_id: Annotated[str | None, ActedUpon("dwc:taxonID")],
    scientific_name_id: Annotated[str | None, ActedUpon("dwc:scientificNameID")],
    accepted_name_usage_id: Annotated[str | None, ActedUpon("dwc:acceptedNameUsageID")],
    parent_name_usage_id: Annotated[str | None, ActedUpon("dwc:parentNameUsageID")],
    original_name_usage_id: Annotated[str | None, ActedUpon("dwc:originalNameUsageID")],
    taxon_concept_id: Annotated[str | None, ActedUpon("dwc:taxonConceptID")],
    scientific_name: Annotated[str | None, ActedUpon("dwc:scientificName")],
    higher_classification: Annotated[str | None, ActedUpon("dwc:higherClassification")],
    kingdom: Annotated[str | None, ActedUpon("dwc:kingdom")],
    phylum: Annotated[str | None, ActedUpon("dwc:phylum")],
    taxonomic_class: Annotated[str | None, ActedUpon("dwc:class")],
    order: Annotated[str | None, ActedUpon("dwc:order")],
    superfamily: Annotated[str | None, ActedUpon("dwc:superfamily")],
    family: Annotated[str | None, ActedUpon("dwc:family")],
    subfamily: Annotated[str | None, ActedUpon("dwc:subfamily")],
    tribe: Annotated[str | None, ActedUpon("dwc:tribe")],
    subtribe: Annotated[str | None, ActedUpon("dwc:subtribe")],
    genus: Annotated[str | None, ActedUpon("dwc:genus")],
    generic_name: Annotated[str | None, ActedUpon("dwc:genericName")],
    subgenus: Annotated[str | None, ActedUpon("dwc:subgenus")],
    infrageneric_epithet: Annotated[str | None, ActedUpon("dwc:infragenericEpithet")],
    specific_epithet: Annotated[str | None, ActedUpon("dwc:specificEpithet")],
    infraspecific_epithet: Annotated[str | None, ActedUpon("dwc:infraspecificEpithet")],
    vernacular_name: Annotated[str | None, ActedUpon("dwc:vernacularName")],
    cultivar_epithet: Annotated[str | None, ActedUpon("dwc:cultivarEpithet")],
) -> DQResponse[ComplianceValue]:
    values = (
        taxon_id,
        scientific_name_id,
        accepted_name_usage_id,
        parent_name_usage_id,
        original_name_usage_id,
        taxon_concept_id,
        scientific_name,
        higher_classification,
        kingdom,
        phylum,
        taxonomic_class,
        order,
        superfamily,
        family,
        subfamily,
        tribe,
        subtribe,
        genus,
        generic_name,
        subgenus,
        infrageneric_epithet,
        specific_epithet,
        infraspecific_epithet,
        vernacular_name,
        cultivar_epithet,
    )
    if all(is_empty(value) for value in values):
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            "No value provided for any Taxon term.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT,
        "Some value provided for at least one Taxon term.",
    )
