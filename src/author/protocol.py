from __future__ import annotations

import re
from .integrity import sha256_text


class ProtocolError(ValueError):
    pass


def extract_enclosure(text: str, tag: str = "CANDIDATE") -> str:
    start = f"<<<BEGIN_{tag}>>>"
    end = f"<<<END_{tag}>>>"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ProtocolError(f"expected exactly one {start}/{end} enclosure")
    a = text.index(start) + len(start)
    b = text.index(end)
    prose = text[a:b].strip("\r\n")
    if b <= a or not prose.strip():
        raise ProtocolError("replacement prose is empty or enclosure is reversed")
    return prose


def extract_new_canon(text: str, tag: str = "CANDIDATE") -> tuple[str, ...]:
    # Dialogue inside the manuscript is never a declaration from its provider.
    trailer = text.rsplit(f"<<<END_{tag}>>>", 1)[-1]
    declarations = re.findall(r"(?im)^NEW_CANON:[ \t]*([^\r\n]*)$", trailer.replace("\r\n", "\n"))
    if not declarations:
        return ("MISSING",)
    if len(declarations) != 1:
        raise ProtocolError("expected at most one NEW_CANON declaration")
    raw = declarations[0].strip()
    if raw.upper() in {"NONE", "UNKNOWN"}:
        return (raw.upper(),)
    facts = tuple(item.strip() for item in raw.split(";"))
    if any(not fact or fact.upper() in {"NONE", "UNKNOWN", "MISSING"} for fact in facts):
        raise ProtocolError("use NONE, UNKNOWN, or a list of concrete canon proposals")
    return facts


def validate_return(text: str, source_sha256: str, tag: str = "CANDIDATE") -> dict:
    return {
        "prose": extract_enclosure(text, tag),
        "return_sha256": sha256_text(text),
        "new_canon": extract_new_canon(text, tag),
        "source_sha256": source_sha256,
    }
