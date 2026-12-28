"""Namespace IRIs shared by the RDF export and the stub generator.

Plain strings: importing this module must not need rdflib."""

FFDQ_IRI = "https://rs.tdwg.org/bdqffdq/terms/"
BDQTEST_IRI = "https://rs.tdwg.org/bdqtest/terms/"

# Prefixes of the terms used in BDQ test annotations ("dwc:eventDate").
PREFIXES = {
    "dwc": "http://rs.tdwg.org/dwc/terms/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "bdqval": "https://rs.tdwg.org/bdqval/terms/",
    "bdqffdq": FFDQ_IRI,
    "oa": "http://www.w3.org/ns/oa#",
}

RESOURCE_TYPES = ("SingleRecord", "MultiRecord")
DEFAULT_RESOURCE_TYPE = "SingleRecord"
