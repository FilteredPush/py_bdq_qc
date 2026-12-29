"""IPNI, the authority for botanical author standard forms.

The ICNafp author comparator asks IPNI whether two author citations (``Desm.``,
``Desmarest``) are the same person. IPNI not answering, or not knowing a citation, means
only that IPNI does not decide, as in the Java comparator. Set the environment variable
``BDQ_QC_IPNI_AUTHORS=false`` to compare without IPNI, or call :func:`set_lookup`.
"""

import json
import os
import re
from collections.abc import Callable
from typing import NamedTuple

from bdq_qc.ffdq.context import Request, ServiceUnavailable
from bdq_qc.providers.standard import IPNI, default_provider

ENABLED_VARIABLE = "BDQ_QC_IPNI_AUTHORS"
API = "https://www.ipni.org/api/1/search"
_STANDARD_FORM = re.compile(r"^[^\W\d_][\w.' -]*$")


class IPNIAuthor(NamedTuple):
    id: str
    standard_form: str
    surname: str
    forename: str


Lookup = Callable[[str], IPNIAuthor | None]
_override: Lookup | None = None


def set_lookup(lookup: Lookup | None) -> None:
    """Replace the IPNI lookup (None restores the live service); for tests."""
    global _override
    _override = lookup


def is_enabled() -> bool:
    return os.environ.get(ENABLED_VARIABLE, "true").strip().lower() != "false"


def normalize(form: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\.\s+", ".", form.strip()))


def lookup_standard_form(form: str | None) -> IPNIAuthor | None:
    """The IPNI author whose standard form is ``form``, or None if IPNI does not know it."""
    if form is None:
        return None
    if _override is not None:
        return _override(form)
    if not is_enabled():
        return None
    standard = normalize(form)
    if not standard or not _STANDARD_FORM.match(standard):
        return None
    try:
        response = default_provider(IPNI).fetch(
            Request.of(API, {"perPage": "10", "f": "f_author", "q": "author std:" + standard})
        )
        if response.status != 200:
            return None
        results = json.loads(response.body).get("results", [])
    except (ServiceUnavailable, ValueError, AttributeError):
        return None
    for author in results:
        if not isinstance(author, dict):
            continue
        found = author.get("standardForm")
        if found and normalize(str(found)) == standard:
            return IPNIAuthor(
                str(author.get("id") or "").strip(),
                str(found),
                str(author.get("surname") or "").strip(),
                str(author.get("forename") or "").strip(),
            )
    return None
