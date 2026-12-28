"""VALIDATION_SCIENTIFICNAMEID_COMPLETE (Step 10).

Port of ``DwCSciNameDQ.validationScientificnameidComplete`` in sci_name_qc, with
the helper classes ``RFC8141URN`` and ``LSID``. The last branch of the Java
implementation parses the value with ``java.net.URI``; :func:`parse_java_uri`
reproduces the part of that parser (RFC 2396 with the IPv6 amendment, as in
OpenJDK 21) that decides whether a host and a path are present.
"""

import ipaddress
import re
import unicodedata
from typing import Annotated, NamedTuple

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    DQResponse,
    ResultState,
    is_empty,
    validation,
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"

_PCHAR = r"[A-Za-z0-9\-\._~!\$&'\(\)\*\+,;=:@]|(%[0-9A-Fa-f]{2})"
_FRAGMENT = "((" + _PCHAR + ")|/|\\?)*"
_NSS = "(" + _PCHAR + ")((" + _PCHAR + ")|/)*"
_NID = r"[A-Za-z0-9][A-Za-z0-9\-]{0,30}[A-Za-z0-9]"
_ASSIGNED_NAME = "([uU][rR][nN]):(" + _NID + "):(" + _NSS + ")"
_RQ_COMPONENT = "(" + _PCHAR + ")" + _FRAGMENT
_RQ_COMPONENTS = r"((\?\+)(" + _RQ_COMPONENT + r"))?((\?=)(" + _RQ_COMPONENT + "))?"
_URN_RFC8141 = re.compile(_ASSIGNED_NAME + _RQ_COMPONENTS + "(#" + _FRAGMENT + ")?")
_INFORMAL_NID = re.compile(r"urn-[1-9][0-9]*")
_BARE_INTEGER = re.compile(r"[0-9]+")
_GBIF_PSEUDO = re.compile(r"gbif:[0-9]+")
_SCOPE_INTEGER = re.compile(r"[a-z]+:[0-9]+")
_SCOPE_UUID = re.compile(r"[a-z]+:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class Urn(NamedTuple):
    nid: str
    nss: str


def parse_rfc8141_urn(value: str) -> Urn | None:
    """``new RFC8141URN(value)``: the NID and NSS, or None where Java throws."""
    match = _URN_RFC8141.fullmatch(value)
    if match is None:
        return None
    nid = match.group(2)
    if nid.startswith("X-"):
        return None
    if nid.startswith("urn-") and not _INFORMAL_NID.fullmatch(nid):
        return None
    return Urn(nid, match.group(3))


def is_lsid(urn: Urn) -> bool:
    """Whether ``new LSID(...)`` succeeds: three or four non-empty parts of the NSS.

    Java's ``String.split`` drops trailing empty strings, so ``a:b:c:`` has three.
    """
    parts = urn.nss.split(":")
    while parts and parts[-1] == "":
        parts.pop()
    return 3 <= len(parts) <= 4 and all(parts[:3])


_ALPHA = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
_DIGIT = frozenset("0123456789")
_ALPHANUM = _ALPHA | _DIGIT
_UNRESERVED = _ALPHANUM | frozenset("_-!.~'()*")
_RESERVED = frozenset(";/?:@&=+$,[]")
_SCHEME = _ALPHANUM | frozenset("+-.")
_HEX = frozenset("0123456789abcdefABCDEF")

# Character classes of java.net.URI; the flag says that escaped octets and
# non-ASCII "other" characters are accepted as well.
_URIC = (_RESERVED | _UNRESERVED, True)
_PATH = (_UNRESERVED | frozenset(":@&=+$,;/"), True)
_USERINFO = (_UNRESERVED | frozenset(";:&=+$,"), True)
_REG_NAME = (_UNRESERVED | frozenset("$,;:@&=+"), True)
_SERVER = (_UNRESERVED | frozenset(";:&=+$,") | _ALPHANUM | frozenset("-.:@[]"), True)
_SERVER_PERCENT = (_SERVER[0] | frozenset("%"), True)


class UriSyntaxError(Exception):
    """The Java ``URISyntaxException``."""


class JavaUri(NamedTuple):
    host: str | None
    path: str | None


def _is_other(char: str) -> bool:
    if ord(char) <= 128:
        return False
    category = unicodedata.category(char)
    return category not in ("Zs", "Zl", "Zp") and not (0x7F <= ord(char) <= 0x9F)


def _scan(text: str, start: int, end: int, mask: tuple[frozenset[str], bool]) -> int:
    chars, escapes = mask
    position = start
    while position < end:
        char = text[position]
        if char in chars:
            position += 1
            continue
        if escapes:
            if char == "%":
                if position + 3 > end or not (
                    text[position + 1] in _HEX and text[position + 2] in _HEX
                ):
                    raise UriSyntaxError("Malformed escape pair")
                position += 3
                continue
            if _is_other(char):
                position += 1
                continue
        break
    return position


def _check(text: str, start: int, end: int, mask: tuple[frozenset[str], bool]) -> None:
    if _scan(text, start, end, mask) < end:
        raise UriSyntaxError("Illegal character")


def _scan_to(text: str, start: int, end: int, stop: str, error: str = "") -> int:
    """Index of the first char of ``stop`` (or ``end``); -1 where an ``error`` char comes first."""
    for position in range(start, end):
        if text[position] in error:
            return -1
        if text[position] in stop:
            return position
    return end


def _scan_byte(text: str, start: int, end: int) -> int:
    position = start
    while position < end and text[position] in _DIGIT:
        position += 1
    if position <= start:
        return position
    number = int(text[start:position])
    if number > 2**31 - 1:
        raise UriSyntaxError("Malformed IPv4 address")
    return start if number > 255 else position


def _scan_ipv4(text: str, start: int, end: int) -> int:
    """``scanIPv4Address``: the end of a dotted quad, -1 when there is none."""
    limit = start
    while limit < end and (text[limit] in _DIGIT or text[limit] == "."):
        limit += 1
    if limit <= start:
        return -1
    position = start
    for index in range(4):
        after = _scan_byte(text, position, limit)
        if after <= position:
            break
        position = after
        if index == 3:
            if position < limit:
                break
            return position
        if position < limit and text[position] == ".":
            position += 1
        else:
            break
    raise UriSyntaxError("Malformed IPv4 address")


def _parse_ipv4(text: str, start: int, end: int) -> tuple[int, str | None]:
    try:
        position = _scan_ipv4(text, start, end)
    except UriSyntaxError:
        return -1, None
    if start < position < end and text[position] != ":":
        position = -1
    return position, text[start:position] if position > start else None


def _parse_hostname(text: str, start: int, end: int) -> tuple[int, str]:
    position = start
    label = -1
    while True:
        after = _scan(text, position, end, (_ALPHANUM, False))
        if after <= position:
            break
        label = position
        position = after
        after = _scan(text, position, end, (_ALPHANUM | {"-"}, False))
        if after > position:
            if text[after - 1] == "-":
                raise UriSyntaxError("Illegal character in hostname")
            position = after
        if position < end and text[position] == ".":
            position += 1
        else:
            break
        if position >= end:
            break
    if position < end and text[position] != ":":
        raise UriSyntaxError("Illegal character in hostname")
    if label < 0:
        raise UriSyntaxError("Expected hostname")
    if label > start and text[label] not in _ALPHA:
        raise UriSyntaxError("Illegal character in hostname")
    return position, text[start:position]


def _parse_server(text: str, start: int, end: int) -> tuple[int, str]:
    position = start
    found = _scan_to(text, position, end, "@", "/?#")
    if found >= position and found < end and text[found] == "@":
        _check(text, position, found, _USERINFO)
        position = found + 1
    if position < end and text[position] == "[":
        position += 1
        close = _scan_to(text, position, end, "]", "/?#")
        if not (close > position and close < end and text[close] == "]"):
            raise UriSyntaxError("Expected closing bracket for IPv6 address")
        literal = text[position:close]
        scope = literal.find("%")
        if scope > 0:
            if scope + 1 == len(literal):
                raise UriSyntaxError("scope id expected")
            if _scan(text, position + scope + 1, close, (_ALPHANUM, False)) < close:
                raise UriSyntaxError("Illegal character in scope id")
            literal = literal[:scope]
        try:
            ipaddress.IPv6Address(literal)
        except ValueError:
            raise UriSyntaxError("Malformed IPv6 address") from None
        host = text[position - 1 : close + 1]
        position = close + 1
    else:
        after, ipv4 = _parse_ipv4(text, position, end)
        if after <= position:
            after, ipv4 = _parse_hostname(text, position, end)
        host = ipv4 if ipv4 is not None else ""
        position = after
    if position < end and text[position] == ":":
        position += 1
        after = _scan_to(text, position, end, "/")
        if after > position:
            if _scan(text, position, after, (_DIGIT, False)) < after:
                raise UriSyntaxError("Illegal character in port number")
            if int(text[position:after]) > 2**31 - 1:
                raise UriSyntaxError("Malformed port number")
            position = after
    if position < end:
        raise UriSyntaxError("Expected port number")
    return position, host


def _parse_authority(text: str, start: int, end: int) -> str | None:
    """The host of the authority in ``text[start:end]`` (None if registry-based)."""
    if _scan_to(text, start, end, "]") > start:
        server = _scan(text, start, end, _SERVER_PERCENT) == end
    else:
        server = _scan(text, start, end, _SERVER) == end
    registry = _scan(text, start, end, _REG_NAME) == end
    if registry and not server:
        return None
    failure: UriSyntaxError | None = None
    stopped = start
    host = None
    if server:
        try:
            stopped, host = _parse_server(text, start, end)
            if stopped < end:
                raise UriSyntaxError("Expected end of authority")
        except UriSyntaxError as error:
            failure, stopped, host = error, start, None
    if stopped < end:
        if registry:
            return None
        if failure is not None:
            raise failure
        raise UriSyntaxError("Illegal character in authority")
    return host


def _parse_hierarchical(text: str, start: int, end: int) -> tuple[int, str | None, str]:
    position = start
    host = None
    if text.startswith("//", position):
        position += 2
        after = _scan_to(text, position, end, "/?#")
        if after > position:
            host = _parse_authority(text, position, after)
            position = after
        elif after >= end:
            raise UriSyntaxError("Expected authority")
    after = _scan_to(text, position, end, "?#")
    _check(text, position, after, _PATH)
    path = text[position:after]
    position = after
    if position < end and text[position] == "?":
        position += 1
        after = _scan_to(text, position, end, "#")
        _check(text, position, after, _URIC)
        position = after
    return position, host, path


def parse_java_uri(text: str) -> JavaUri:
    """``new URI(text)``, reduced to ``getHost()`` and ``getPath()``; raises UriSyntaxError."""
    end = len(text)
    host: str | None = None
    path: str | None
    colon = _scan_to(text, 0, end, ":", "/?#")
    if colon >= 0 and colon < end and text[colon] == ":":
        if colon == 0:
            raise UriSyntaxError("Expected scheme name")
        if text[0] not in _ALPHA:
            raise UriSyntaxError("Illegal character in scheme name")
        _check(text, 1, colon, (_SCHEME, False))
        position = colon + 1
        if position < end and text[position] == "/":
            position, host, path = _parse_hierarchical(text, position, end)
        else:
            stop = _scan_to(text, position, end, "#")
            if stop <= position:
                raise UriSyntaxError("Expected scheme-specific part")
            _check(text, position, stop, _URIC)
            position, path = stop, None
    else:
        position, host, path = _parse_hierarchical(text, 0, end)
    if position < end and text[position] == "#":
        _check(text, position + 1, end, _URIC)
        position = end
    if position < end:
        raise UriSyntaxError("Expected end of URI")
    return JavaUri(host, path)


def _response(value: ComplianceValue, comment: str) -> DQResponse[ComplianceValue]:
    return DQResponse(ResultState.RUN_HAS_RESULT, value, comment)


@validation(
    label="VALIDATION_SCIENTIFICNAMEID_COMPLETE",
    guid="6eeac3ed-f691-457f-a42e-eaa9c8a71ce8",
    version=_VERSION.format(guid="6eeac3ed-f691-457f-a42e-eaa9c8a71ce8"),
    specification=(
        "INTERNAL_PREREQUISITES_NOT_MET if dwc:scientificNameID is bdqval:Empty; COMPLIANT if "
        "(1) dwc:scientificNameID is a validly formed LSID, or (2) dwc:scientificNameID is a "
        "validly formed URN with at least NID and NSS present, or (3) dwc:scientificNameID is "
        "in the form scope:value, or (4) dwc:scientificNameID is a validly formed URI with host "
        'and path where path consists of more than just "/"; otherwise NOT_COMPLIANT'
    ),
)
def validation_scientificnameid_complete(
    scientific_name_id: Annotated[str | None, ActedUpon("dwc:scientificNameID")],
) -> DQResponse[ComplianceValue]:
    value = scientific_name_id
    if value is None or is_empty(value):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "No value provided for scientificNameId.",
        )
    if _BARE_INTEGER.fullmatch(value):
        return _response(
            ComplianceValue.NOT_COMPLIANT,
            f"Provided scientificNameID [{value}] is a bare integer without an authority "
            "and this is incomplete.",
        )
    urn = parse_rfc8141_urn(value)
    if urn is not None:
        if urn.nid.lower() == "lsid":
            if is_lsid(urn):
                return _response(
                    ComplianceValue.COMPLIANT, "Provided scientificNameID recognized as an LSID."
                )
            return _response(
                ComplianceValue.NOT_COMPLIANT,
                f"Provided value for scientificNameID [{value}] claims to be an lsid, "
                "but is not correctly formatted as such.",
            )
        return _response(
            ComplianceValue.COMPLIANT, "Provided scientificNameID recognized as an URN."
        )
    if _GBIF_PSEUDO.fullmatch(value):
        return _response(
            ComplianceValue.COMPLIANT,
            "Provided scientificNameID recognized as a GBIF taxon identifier using the "
            "pseudo-namespace gbif:",
        )
    lowered = value.lower()
    if _SCOPE_INTEGER.fullmatch(lowered):
        return _response(
            ComplianceValue.COMPLIANT,
            f"Provided scientificNameID [{value}] matches the pattern scope:value "
            "where value is an integer.",
        )
    if _SCOPE_UUID.fullmatch(lowered):
        return _response(
            ComplianceValue.COMPLIANT,
            f"Provided scientificNameID [{value}] matches the pattern scope:value "
            "where value is a uuid.",
        )
    try:
        uri = parse_java_uri(value)
    except UriSyntaxError:
        return _response(
            ComplianceValue.NOT_COMPLIANT,
            f"Provided value for scientificNameID [{value}] is not a LSID, URN, URI, "
            "or identifier in the form scope:value.",
        )
    if uri.host and uri.path and uri.path != "/":
        if uri.host.lower() == "www.gbif.org" and uri.path == "/species/":
            return _response(
                ComplianceValue.NOT_COMPLIANT,
                "Provided scientificNameID recognized as GBIF species URL, "
                f"but lacks the ID [{value}]",
            )
        return _response(
            ComplianceValue.COMPLIANT,
            "Provided scientificNameID recognized as an URI with host, and path.",
        )
    return _response(
        ComplianceValue.NOT_COMPLIANT,
        f"Provided scientificNameID may be a URI, but doesn't have host and path [{value}]",
    )
