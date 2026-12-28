"""The one evaluation of ``bdqval:Empty`` / ``bdqval:NotEmpty``.

A value is Empty when it does not contain any characters other than those in
the range U+0000 to U+0020 (BDQ implementers guide, section 2.2.1); Darwin
Core input is a string or ``None``. Every Test in every domain must use these
functions rather than test for emptiness itself. Strings such as ``"none"``,
``"null"``, ``"\\N"`` or ``"0"`` are NotEmpty, as is U+007F.
"""

import re

_HAS_CONTENT = re.compile(r"[^\x00-\x20]")


def is_empty(value: str | None) -> bool:
    """Return True for ``None`` and for strings made only of U+0000-U+0020."""
    if value is None:
        return True
    if not isinstance(value, str):
        raise TypeError(f"Darwin Core input must be str or None, not {type(value).__name__}")
    return _HAS_CONTENT.search(value) is None


def is_not_empty(value: str | None) -> bool:
    """Return the negation of :func:`is_empty`."""
    return not is_empty(value)
