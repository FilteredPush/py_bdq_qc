"""Scientific-name quality checks."""

from bdq_qc.ffdq import Registry
from bdq_qc.sciname import identifier, notempty

registry = Registry()
for _function in (
    identifier.validation_scientificnameid_complete,
    notempty.validation_kingdom_notempty,
    notempty.validation_namepublishedinyear_notempty,
    notempty.validation_scientificname_notempty,
    notempty.validation_scientificnameauthorship_notempty,
    notempty.validation_scientificnameid_notempty,
    notempty.validation_taxon_notempty,
    notempty.validation_taxonrank_notempty,
):
    registry.register(_function)
del _function
