"""Record and occurrence metadata quality checks."""

from bdq_qc.ffdq import Registry

from . import notempty

registry = Registry()
for _function in (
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
