"""Scientific-name quality checks."""

from bdq_qc.ffdq import Registry
from bdq_qc.providers import CATALOGUE_OF_LIFE, GBIF_RANK_VOCABULARY
from bdq_qc.sciname import higher_taxon, identifier, notempty, polynomial, rank, resolution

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
    polynomial.validation_polynomial_consistent,
):
    registry.register(_function)
del _function

registry.register_factory(rank.taxonrank_standard, requires=(GBIF_RANK_VOCABULARY,))
registry.register_factory(rank.taxonrank_standardized, requires=(GBIF_RANK_VOCABULARY,))
for _factory in (
    higher_taxon.validation_kingdom_found,
    higher_taxon.validation_phylum_found,
    higher_taxon.validation_class_found,
    higher_taxon.validation_order_found,
    higher_taxon.validation_family_found,
    higher_taxon.validation_genus_found,
):
    registry.register_factory(_factory, requires=(CATALOGUE_OF_LIFE,))
del _factory

for _factory in (
    resolution.scientificname_found,
    resolution.taxon_unambiguous,
    resolution.scientificnameid_from_taxon,
    resolution.scientificname_from_scientificnameid,
    resolution.classification_consistent,
):
    registry.register_factory(_factory, requires=(CATALOGUE_OF_LIFE,))
del _factory
