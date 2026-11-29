"""Export a ``Book`` to BibTeX, RIS or CSL-JSON.

These three formats are small, stable text mappings of a handful of fields
(title, author, publisher, year, ISBN). Existing converters — bibtexparser,
pybtex, rispy, citeproc-py, betterbib, commonmeta-py — either parse rather
than generate, pull in lxml or a full CSL processor, or want a newer Python
than hondana supports. Since hondana is dependency-free and ``Book`` is a
flat record, the exporters live here as plain functions.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Sequence, Union

from .isbn import hyphenate
from .lookup import Book
from .names import Name, parse_names

__all__ = ["to_bibtex", "to_ris", "to_csl", "dumps", "FORMATS", "RIS_LICENCE_PREFIX"]

FORMATS = ("bibtex", "ris", "csl")

_YEAR = re.compile(r"(\d{4})")

# LaTeX specials, replaced in a single pass by _bibtex_escape().
_BIBTEX_SPECIALS = (
    ("\\", r"\textbackslash{}"),
    ("{", r"\{"),
    ("}", r"\}"),
    ("$", r"\$"),
    ("%", r"\%"),
    ("&", r"\&"),
    ("#", r"\#"),
    ("_", r"\_"),
    ("~", r"\textasciitilde{}"),
    ("^", r"\textasciicircum{}"),
)


def _year(book: Book) -> str:
    m = _YEAR.search(book.year or "")
    return m.group(1) if m else ""


def _isbn(book: Book) -> str:
    return hyphenate(book.isbn) or book.isbn


def citation_key(book: Book) -> str:
    """ASCII-safe, unique-enough key: ``isbn`` plus the 13 digits, or a fallback."""
    digits = re.sub(r"\D", "", book.isbn or "")
    if digits:
        return "isbn" + digits
    slug = re.sub(r"[^A-Za-z0-9]+", "", (book.title or "book"))[:24] or "book"
    return slug + (_year(book) or "")


def split_authors(author: str) -> List[str]:
    """Split a source author string into individual names, dropping role words
    and life dates. Authority forms come back as ``family, given``
    (``"夏目,漱石,1867-1916"`` → ``["夏目, 漱石"]``); see :mod:`hondana.names`."""
    return [str(n) for n in parse_names(author)]


def _csl_name(name: Name) -> Dict[str, str]:
    if name.family and name.given:
        return {"family": name.family, "given": name.given}
    return {"literal": str(name)}


_BIBTEX_ESCAPES = dict(_BIBTEX_SPECIALS)
_BIBTEX_SPECIAL_RE = re.compile("[" + re.escape("".join(_BIBTEX_ESCAPES)) + "]")


def _bibtex_escape(value: str) -> str:
    # One pass, so the braces in ``\textbackslash{}`` are not escaped again.
    return _BIBTEX_SPECIAL_RE.sub(lambda m: _BIBTEX_ESCAPES[m.group(0)], value)


def _bibtex_field(name: str, value: str) -> str:
    return f"  {name} = {{{_bibtex_escape(value)}}}"


# Japan Search metadata rights, when present:
#   licence      → BibTeX ``copyright``, RIS ``N1  - Licence: …``, CSL ``license``
#   attribution  → BibTeX ``note``,        RIS ``N1``,                CSL ``note``
# These describe the *metadata*, not the book's own copyright. Records
# with neither field export exactly as they did before this mapping.
# ``Licence:`` is the RIS convention ``loads()`` recognises (also ``License:``).
RIS_LICENCE_PREFIX = "Licence: "


def _credits(book: Book) -> tuple[str, str]:
    return (book.licence or "").strip(), (book.attribution or "").strip()


def to_bibtex(book: Book) -> str:
    """Render one book as a UTF-8 BibTeX ``@book`` entry."""
    fields = [_bibtex_field("title", book.title)] if book.title else []
    authors = split_authors(book.author)
    if authors:
        fields.append(_bibtex_field("author", " and ".join(authors)))
    if book.publisher:
        fields.append(_bibtex_field("publisher", book.publisher))
    year = _year(book)
    if year:
        fields.append(_bibtex_field("year", year))
    isbn = _isbn(book)
    if isbn:
        fields.append(_bibtex_field("isbn", isbn))
    licence, attribution = _credits(book)
    if licence:
        fields.append(_bibtex_field("copyright", licence))
    if attribution:
        fields.append(_bibtex_field("note", attribution))
    body = ",\n".join(fields)
    return f"@book{{{citation_key(book)},\n{body}\n}}\n"


def to_ris(book: Book) -> str:
    """Render one book as a RIS record (``TY BOOK`` … ``ER``)."""
    lines = ["TY  - BOOK"]
    if book.title:
        lines.append(f"TI  - {book.title}")
    for name in split_authors(book.author):
        lines.append(f"AU  - {name}")
    if book.publisher:
        lines.append(f"PB  - {book.publisher}")
    year = _year(book)
    if year:
        lines.append(f"PY  - {year}")
    isbn = _isbn(book)
    if isbn:
        lines.append(f"SN  - {isbn}")
    licence, attribution = _credits(book)
    if attribution:
        for line in attribution.split("\n"):
            lines.append(f"N1  - {line}")
    if licence:
        lines.append(f"N1  - {RIS_LICENCE_PREFIX}{licence}")
    lines.append("ER  - ")
    return "\n".join(lines) + "\n"


def to_csl(book: Book) -> Dict[str, Any]:
    """Return one book as a CSL-JSON item (a plain dict, not a string)."""
    item: Dict[str, Any] = {"id": citation_key(book), "type": "book"}
    if book.title:
        item["title"] = book.title
    authors = parse_names(book.author)
    if authors:
        item["author"] = [_csl_name(n) for n in authors]
    if book.publisher:
        item["publisher"] = book.publisher
    year = _year(book)
    if year:
        item["issued"] = {"date-parts": [[int(year)]]}
    isbn = _isbn(book)
    if isbn:
        item["ISBN"] = isbn
    licence, attribution = _credits(book)
    if licence:
        item["license"] = licence
    if attribution:
        item["note"] = attribution
    return item


def dumps(books: Union[Book, Iterable[Book]], fmt: str) -> str:
    """Serialise one book or a sequence to ``bibtex``, ``ris`` or ``csl``.

    CSL-JSON is a single object for one book and a JSON array for many,
    matching the CLI's existing JSON behaviour.
    """
    if fmt not in FORMATS:
        raise ValueError(f"unknown format: {fmt!r} (expected {', '.join(FORMATS)})")
    items: Sequence[Book] = [books] if isinstance(books, Book) else list(books)
    if fmt == "bibtex":
        return "".join(to_bibtex(b) for b in items)
    if fmt == "ris":
        return "\n".join(to_ris(b) for b in items)
    payload: Union[Dict[str, Any], List[Dict[str, Any]]] = to_csl(items[0]) if len(items) == 1 else [to_csl(b) for b in items]
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
