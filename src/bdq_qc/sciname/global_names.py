"""The Global Names parser, the first splitter of a name string into name and authorship.

A port of ``GNIService.obtainNameAuthorParse`` and its use in
``SciNameUtils.getNameWithoutAuthorship``: the Java Test asks the Global Names parser
(https://parser.globalnames.org/) before the GBIF name parser. As in Java, a parser that is
unreachable, answers with something unreadable or does not parse the string only means the
next splitter is used. Set the environment variable
``BDQ_QC_GLOBAL_NAMES=false`` to split without the service, or call :func:`set_parser`.
"""

import json
import os
import urllib.parse
from collections.abc import Callable

from bdq_qc.ffdq.context import ConfigurationError, Context, Request, ServiceUnavailable
from bdq_qc.providers.standard import GLOBAL_NAMES_PARSER

ENABLED_VARIABLE = "BDQ_QC_GLOBAL_NAMES"
API = "https://parser.globalnames.org/api/v1/"

Parser = Callable[[str], tuple[str, str] | None]
_override: Parser | None = None


def set_parser(parser: Parser | None) -> None:
    """Replace the Global Names parser (None restores the live service); for tests."""
    global _override
    _override = parser


def is_enabled() -> bool:
    return os.environ.get(ENABLED_VARIABLE, "true").strip().lower() != "false"


def parse_name_authorship(context: Context, text: str) -> tuple[str, str] | None:
    """The name and authorship the Global Names parser gives for ``text``, or None.

    The authorship is what remains of the verbatim string once the canonical form is removed, as
    in the Java port, so it is not the parsed authorship where the canonical form is not a
    substring of the verbatim string (a hybrid formula, a subgenus).
    """
    if _override is not None:
        return _override(text)
    if not is_enabled():
        return None
    try:
        provider = context.provider(GLOBAL_NAMES_PARSER)
        response = provider.fetch(Request.of(API + urllib.parse.quote(text, safe="")))
    except (ConfigurationError, ServiceUnavailable):
        return None
    if response.status != 200:
        return None
    try:
        results = json.loads(response.body)
        match = results[0]
        canonical = match["canonical"]["full"]
        verbatim = match["verbatim"]
    except (ValueError, LookupError, TypeError):
        return None
    if not isinstance(canonical, str) or not isinstance(verbatim, str):
        return None
    return canonical, verbatim.replace(canonical, "").strip()
