"""Record and occurrence metadata quality checks."""

from bdq_qc.ffdq import Registry
from bdq_qc.providers.standard import ANNOSYS, GBIF_OCCURRENCES, WEB_ANNOTATION

from . import annotation, conditional, counting, gbif, gbif_lists, license, local, notempty
from .vocabulary import GBIF_VOCABULARIES

registry = Registry()
for _factory in (
    gbif.establishmentmeans_standard,
    gbif.establishmentmeans_standardized,
    gbif.degreeofestablishment_standard,
    gbif.degreeofestablishment_standardized,
    gbif.occurrencestatus_standardized,
    gbif_lists.pathway_standard,
    gbif_lists.pathway_standardized,
    gbif_lists.sex_standard,
    gbif_lists.sex_standardized,
    gbif_lists.typestatus_standard,
    gbif_lists.typestatus_standardized,
):
    registry.register_factory(_factory, requires=(GBIF_VOCABULARIES,))
del _factory
registry.register_factory(
    annotation.issue_annotation_notempty, requires=(ANNOSYS, GBIF_OCCURRENCES, WEB_ANNOTATION)
)
for _function in (
    conditional.amendment_occurrencestatus_assumeddefault,
    counting.measure_amendments_proposed,
    counting.measure_validationtests_compliant,
    counting.measure_validationtests_notcompliant,
    counting.measure_validationtests_prerequisitesnotmet,
    license.validation_license_standard,
    license.amendment_license_standardized,
    local.validation_dctype_standard,
    local.amendment_dctype_standardized,
    local.validation_basisofrecord_standard,
    local.amendment_basisofrecord_standardized,
    local.validation_occurrencestatus_standard,
    notempty.issue_datageneralizations_notempty,
    notempty.issue_establishmentmeans_notempty,
    notempty.validation_basisofrecord_notempty,
    notempty.validation_dctype_notempty,
    notempty.validation_license_notempty,
    notempty.validation_occurrenceid_notempty,
    notempty.validation_occurrencestatus_notempty,
):
    registry.register(_function)
del _function
