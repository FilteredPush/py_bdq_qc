"""Namespaces shared by the RDF export and the stub generator."""

from rdflib import Namespace

FFDQ = Namespace("https://rs.tdwg.org/bdqffdq/terms/")
BDQTEST = Namespace("https://rs.tdwg.org/bdqtest/terms/")

# Prefixes of the terms used in BDQ test annotations ("dwc:eventDate").
PREFIXES = {
    "dwc": "http://rs.tdwg.org/dwc/terms/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "bdqval": "https://rs.tdwg.org/bdqval/terms/",
    "bdqffdq": str(FFDQ),
    "oa": "http://www.w3.org/ns/oa#",
}

RESOURCE_TYPES = ("SingleRecord", "MultiRecord")
DEFAULT_RESOURCE_TYPE = "SingleRecord"
