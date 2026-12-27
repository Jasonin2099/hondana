"""Read back the BibTeX, RIS and CSL-JSON that :mod:`hondana.export` writes.

This is deliberately *not* a general parser. It reads the fields hondana
exports — title, author, publisher, year, ISBN, series / volume / edition,
and when present the metadata
licence and 出典 credit line — from files hondana (or a
reference manager writing the same simple shapes) produced, so a reading list
can go ``lookup → .bib → edit → back into Book``. For arbitrary BibTeX
(``@string`` macros, ``#`` concatenation, crossref, LaTeX accents) use
bibtexparser or pybtex; for every RIS tag use rispy; for full CSL use
citeproc-py. Those are all heavier than this module needs to be.

What is understood:

* BibTeX: any ``@type{key, …}`` entry (``@comment`` / ``@string`` /
  ``@preamble`` are skipped), values in ``{…}`` (nested braces ok), ``"…"`` or
  bare numbers (and the month macros ``jan`` … ``dec``); ``author`` split on ``and`` (likewise ``editor``,
  ``translator``, ``illustrator``, ``editora``); ``series``, ``volume``,
  ``edition``; ``month`` (or a biblatex ``date``); ``yomi`` (author
  reading, pBibTeX) and biblatex ``sortname`` / ``sorttitle`` (the ``yomi`` list
  is tied back to the author names when it has one entry per author); ``langid``
  (or ``language``); ``origtitle`` / ``origlanguage`` (original title of a
  translation); ``subtitle`` (joined back onto the title as ``main : sub``),
  ``pagetotal``, ``address`` / ``location`` (place of publication); the escapes ``to_bibtex`` writes
  are undone and remaining case-protecting braces dropped; ``copyright`` is
  the metadata licence, ``note`` the credit line.
* RIS: ``TY`` … ``ER`` records; ``TI``/``T1``, ``AU``/``A1``, ``A2``/``ED``
  (editor), ``A4`` (translator), ``T2``/``T3`` (series), ``VL``, ``ET``, ``PB``,
  ``PY``/``Y1``/``DA`` (year taken from the first four digits, month from
  ``DA`` ``YYYY/MM``), ``CY`` (place of publication), ``SN``, ``LA`` (language);
  ``N1`` is the credit line, except a line ``Licence:`` / ``License:`` which
  is the metadata licence.
* CSL-JSON: one item or an array; ``title``, ``author`` (``literal`` or
  ``family`` + ``given``) and the other name roles hondana writes,
  ``collection-title``, ``volume``, ``edition``, ``publisher``, ``issued``
  (``date-parts``, ``raw`` or ``literal``), ``ISBN``, ``language``, ``original-title``, ``publisher-place``,
  ``number-of-pages``, ``dimensions``, and ``title-short`` when ``title`` starts
  with it and `` : `` (the subtitle is the rest); ``license`` (or ``licence``) is the
  metadata licence, ``note`` the credit line.

People with another role than author go to ``Book.contributors``.

The entry type is kept: a record that is not a book (BibTeX ``@article``, RIS
``TY  - JOUR``, CSL ``"type": "article-journal"`` …) gets ``Book.kind`` as written,
and its journal name goes to ``Book.journal`` (BibTeX ``journal`` /
``journaltitle``, or ``booktitle`` for the in-book types; RIS ``T2`` of a journal
type; CSL ``container-title``). The exporters write both back as they were
read. ``@book`` / ``BOOK`` / ``book`` stay ``Book.kind == "book"``. BibTeX ``abstract``,
CSL ``abstract`` and RIS ``AB`` (or ``N2``) are read into ``Book.description``.
BibTeX ``abstract`` keeps its line breaks; other BibTeX fields still collapse
whitespace, as wrapped titles need.
Several authors are joined with ``"; "`` — :func:`hondana.export.split_authors`
splits on it, so ``dumps(loads(text))`` gives the same authors back. ISBNs
that check out are stored as 13 digits like the lookup sources do; anything
else is kept as written. ``Book.source`` is the format name.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from .isbn import is_valid, to_isbn13
from .lookup import _ISBD_SEP, Book, series_number_of

__all__ = ["from_bibtex", "from_ris", "from_csl", "loads", "sniff"]

_YEAR = re.compile(r"\d{4}")
_RIS_LINE = re.compile(r"^([A-Z][A-Z0-9])  -(?: (.*))?$")
# Matches the ``Licence:`` prefix :data:`hondana.export.RIS_LICENCE_PREFIX`
# writes, and the American spelling.
_RIS_LICENCE = re.compile(r"^(?:Licence|License)\s*:\s*(.+)$")
_BIBTEX_SKIP = {"comment", "string", "preamble"}
# BibTeX entry types whose container title is ``booktitle`` (a book or proceedings).
_BIBTEX_IN_BOOK = {"inproceedings", "conference", "incollection", "inbook"}
# Entry types whose ``number`` is not a number within a series: the issue of
# a journal (@article, @periodical), the report number (@report, @techreport)
# and the patent number (biblatex manual, § 2.2.2 "number").
_BIBTEX_NUMBER_NOT_SERIES = {"article", "periodical", "suppperiodical", "report", "techreport", "patent"}
# Contributor roles besides the author (see hondana.export).
_BIBTEX_OTHER_ROLES = (("editor", "editor"), ("translator", "translator"), ("illustrator", "illustrator"))
_RIS_OTHER_ROLES = (("A2", "editor"), ("ED", "editor"), ("A4", "translator"))
_CSL_OTHER_ROLES = (("editor", "editor"), ("translator", "translator"), ("illustrator", "illustrator"),
                    ("editorial-director", "supervisor"), ("contributor", "contributor"))

# The inverse of export._BIBTEX_SPECIALS (plus the brace-less forms of the two
# text commands, which BibTeX tools also write).
_BIBTEX_UNESCAPE = (
    (r"\textbackslash{}", "\x00"),
    (r"\textbackslash", "\x00"),
    (r"\textasciitilde{}", "~"),
    (r"\textasciitilde", "~"),
    (r"\textasciicircum{}", "^"),
    (r"\textasciicircum", "^"),
    (r"\{", "\x01"),
    (r"\}", "\x02"),
    (r"\$", "$"),
    (r"\%", "%"),
    (r"\&", "&"),
    (r"\#", "#"),
    (r"\_", "_"),
)


def _language(value: str) -> str:
    from .lookup import language_tag
    return language_tag(value)


def _isbn(value: str) -> str:
    value = (value or "").strip()
    # RIS / CSL may carry several ISBNs ("978… 978…", "978…; 978…"); keep the first.
    first = re.split(r"[\s;,]+", value)[0] if value else ""
    if first and is_valid(first):
        return to_isbn13(first)
    return value


def _year(value: str) -> str:
    m = _YEAR.search(value or "")
    return m.group(0) if m else ""


_MONTH_NAMES = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def _issued(year: str, month: str) -> str:
    """``YYYY-MM`` from a year and a month written as ``6``, ``06``, ``jun`` or ``June``."""
    month = (month or "").strip().lower()
    n = int(month) if month.isdigit() else (_MONTH_NAMES.index(month[:3]) + 1 if month[:3] in _MONTH_NAMES else 0)
    return f"{year}-{n:02d}" if year and 1 <= n <= 12 else ""


def _ris_month(value: str) -> str:
    """Month from a RIS ``DA`` / ``PY`` value ``YYYY/MM/DD/other``."""
    parts = (value or "").split("/")
    return parts[1] if len(parts) > 1 else ""


def _credits_from_n1(notes: List[str]) -> tuple[str, str]:
    """Split RIS ``N1`` lines into (licence, attribution)."""
    licence, lines = "", []
    for value in notes:
        m = _RIS_LICENCE.match(value)
        if m and not licence:
            licence = m.group(1).strip()
        else:
            lines.append(value)
    return licence, "\n".join(lines)


def _book(
    fmt: str,
    title: str,
    authors: List[str],
    publisher: str,
    year: str,
    isbn: str,
    licence: str = "",
    attribution: str = "",
    others: Optional[List[Tuple[str, str]]] = None,
    series: str = "",
    volume: str = "",
    edition: str = "",
    month: str = "",
    title_reading: str = "",
    author_reading: str = "",
    language: str = "",
    original_title: str = "",
    original_language: str = "",
    person_readings: Optional[List[Tuple[str, str]]] = None,
    subtitle: str = "",
    pages: str = "",
    size: str = "",
    publisher_place: str = "",
    series_number: str = "",
    description: str = "",
    kind: str = "",
    journal: str = "",
) -> Book:
    authors = [a.strip() for a in authors if a.strip()]
    others = [(n.strip(), r) for n, r in (others or []) if n.strip()]
    title, subtitle = title.strip(), (subtitle or "").strip()
    if subtitle and title:  # "main" + "sub" read back as the full title Book.title holds
        title = f"{title}{_ISBD_SEP}{subtitle}"
    elif subtitle:
        subtitle = ""
    page_count = re.match(r"\s*(\d+)\s*$", str(pages or ""))
    return Book(
        isbn=_isbn(isbn),
        title=title,
        subtitle=subtitle,
        pages=int(page_count.group(1)) if page_count else 0,
        size=(size or "").strip(),
        publisher_place=(publisher_place or "").strip(),
        author="; ".join(authors),
        # Roles are only kept when someone is not an author, so plain files
        # read back exactly as before.
        contributors=[(a, "author") for a in authors] + others if others else [],
        publisher=publisher.strip(),
        year=_year(year),
        issued=_issued(_year(year), month),
        title_reading=(title_reading or "").strip(),
        author_reading=(author_reading or "").strip(),
        person_readings=[(n.strip(), r.strip()) for n, r in (person_readings or []) if n.strip() and r.strip()],
        language=_language(language),
        original_title=(original_title or "").strip(),
        original_language=_language(original_language) if (original_title or "").strip() else "",
        source=fmt,
        series=_series_kept_joined(series, series_number),
        series_number=(series_number or "").strip() or series_number_of(series),
        volume=(volume or "").strip(),
        edition=(edition or "").strip(),
        licence=(licence or "").strip(),
        attribution=(attribution or "").strip(),
        description=(description or "").strip(),
        kind=(kind or "").strip() or "book",
        journal=(journal or "").strip() if (kind or "").strip().lower() not in ("", "book") else "",
    )


def _series_kept_joined(series: str, number: str) -> str:
    """``series`` as read, unless a separate number is given and ``series`` is the name only.

    hondana writes the joined series (``岩波新書 新赤版 ; 1994``) plus the number
    on its own, so reading its own output back changes nothing. Other files
    often keep the name and the number apart (``series = {岩波新書 新赤版}``,
    ``number = {1994}``); those are joined in the same ISBD form, so
    ``Book.series`` always keeps the number.
    """
    series, number = (series or "").strip(), (number or "").strip()
    if series and number and not series_number_of(series):
        return f"{series} ; {number}"
    return series


# --- BibTeX -----------------------------------------------------------------

def _bibtex_unescape(value: str, *, keep_newlines: bool = False) -> str:
    for src, dst in _BIBTEX_UNESCAPE:
        value = value.replace(src, dst)
    # Remaining braces only protect case ({NHK}); drop them.
    value = value.replace("{", "").replace("}", "")
    if keep_newlines:
        # ``abstract`` is the publisher's description: keep paragraph breaks,
        # collapse only the spaces / tabs BibTeX wrapping may add on a line.
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        lines = [re.sub(r"[ \t\f\v]+", " ", line).strip() for line in value.split("\n")]
        while lines and not lines[0]:
            lines.pop(0)
        while lines and not lines[-1]:
            lines.pop()
        value = "\n".join(lines)
    else:
        value = re.sub(r"\s+", " ", value).strip()
    return value.replace("\x00", "\\").replace("\x01", "{").replace("\x02", "}")


def _braced(text: str, i: int, close: str) -> tuple[str, int]:
    """Read from just after an opening ``{`` or ``"`` to its partner."""
    depth, start = 0, i
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            if depth == 0 and close == "}":
                return text[start:i], i + 1
            depth -= 1
        elif ch == '"' and close == '"' and depth == 0:
            return text[start:i], i + 1
        i += 1
    raise ValueError("unterminated BibTeX value")


def _bibtex_fields(body: str) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    i = 0
    field_re = re.compile(r"\s*,?\s*([A-Za-z][\w\-:.]*)\s*=\s*")
    while i < len(body):
        m = field_re.match(body, i)
        if not m:
            break
        name, i = m.group(1).lower(), m.end()
        if i >= len(body):
            break
        if body[i] == "{":
            raw, i = _braced(body, i + 1, "}")
        elif body[i] == '"':
            raw, i = _braced(body, i + 1, '"')
        else:
            n = re.match(r"[^,}\s]*", body[i:])
            raw = n.group(0) if n else ""
            i += len(raw)
        fields.setdefault(name, _bibtex_unescape(raw, keep_newlines=(name == "abstract")))
    return fields


def _bibtex_reading_list(value: str) -> str:
    """Turn a BibTeX ``yomi`` / ``sortname`` list into ``Book.author_reading``."""
    parts = [p.strip() for p in re.split(r"\s+and\s+", value or "") if p.strip()]
    return "; ".join(parts)


def _paired_readings(names: List[str], reading: str) -> List[Tuple[str, str]]:
    """``(name, reading)`` when ``reading`` (``"; "`` list) has one entry per name."""
    parts = [p for p in (reading or "").split("; ") if p]
    return list(zip(names, parts)) if parts and len(parts) == len(names) else []


def from_bibtex(text: str) -> List[Book]:
    """Books from BibTeX entries (the subset ``to_bibtex`` writes; see module doc)."""
    books: List[Book] = []
    i = 0
    head = re.compile(r"@\s*([A-Za-z]+)\s*([{(])")
    while True:
        m = head.search(text, i)
        if not m:
            break
        entry_type, opener = m.group(1), m.group(2)
        kind = entry_type.lower()
        body, i = _braced(text, m.end(), "}") if opener == "{" else _paren(text, m.end())
        if kind in _BIBTEX_SKIP:
            continue
        # Drop the citation key ("isbn978…,").
        key_end = body.find(",")
        fields = _bibtex_fields(body[key_end + 1:] if key_end >= 0 else "")
        def names(key: str) -> List[str]:
            return re.split(r"\s+and\s+", fields[key]) if fields.get(key) else []
        others = [(n, role) for key, role in _BIBTEX_OTHER_ROLES for n in names(key)]
        if fields.get("editora"):
            role = "supervisor" if fields.get("editoratype", "collaborator") == "collaborator" else "editor"
            others += [(n, role) for n in names("editora")]
        reading = _bibtex_reading_list(fields.get("sortname", "") or fields.get("yomi", ""))
        # yomi / sortname hold one reading per author (per other person for a
        # book with no author), so they can be tied back to those names.
        paired = _paired_readings(names("author") or [n for n, _ in others], reading)
        books.append(_book(
            "bibtex", fields.get("title", ""), names("author"), fields.get("publisher", ""),
            fields.get("year", "") or fields.get("date", ""), fields.get("isbn", ""),
            fields.get("copyright", ""), fields.get("note", ""), others,
            fields.get("series", ""), fields.get("volume", ""), fields.get("edition", ""),
            fields.get("month", "") or _date_month(fields.get("date", "")),
            fields.get("sorttitle", ""),
            reading,
            fields.get("langid", "") or fields.get("language", ""),
            fields.get("origtitle", ""), fields.get("origlanguage", ""),
            paired,
            fields.get("subtitle", ""), fields.get("pagetotal", ""), "",
            fields.get("address", "") or fields.get("location", ""),
            series_number="" if kind in _BIBTEX_NUMBER_NOT_SERIES else fields.get("number", ""),
            description=fields.get("abstract", ""),
            # ``@book`` stays Book.kind "book"; any other entry type is kept as written
            kind="" if kind == "book" else entry_type,
            journal=(fields.get("booktitle", "") if kind in _BIBTEX_IN_BOOK
                     else fields.get("journal", "") or fields.get("journaltitle", "")) if kind != "book" else "",
        ))
    return books


def _date_month(value: str) -> str:
    """Month from a biblatex ``date`` (``2003-06`` / ``2003-06-10``)."""
    m = re.match(r"^\d{4}-(\d{2})", value or "")
    return m.group(1) if m else ""


def _paren(text: str, i: int) -> tuple[str, int]:
    end = text.find(")", i)
    if end < 0:
        raise ValueError("unterminated BibTeX entry")
    # @entry( … ) is legal BibTeX; good enough as long as no value contains ")".
    return text[i:end], end + 1


# --- RIS --------------------------------------------------------------------

def from_ris(text: str) -> List[Book]:
    """Books from RIS records (``TY`` … ``ER``), reading the tags ``to_ris`` writes."""
    books: List[Book] = []
    rec: Optional[Dict[str, List[str]]] = None
    ty = ""
    for line in text.lstrip("\ufeff").splitlines():
        m = _RIS_LINE.match(line.rstrip("\r"))
        if not m:
            continue
        tag, value = m.group(1), (m.group(2) or "").strip()
        if tag == "TY":
            rec = {}
            ty = value
            continue
        if rec is None:
            continue
        if tag == "ER":
            books.append(_ris_book(rec, ty))
            rec = None
            continue
        if value:
            rec.setdefault(tag, []).append(value)
    return books


# RIS types whose T2 is a series, as for BOOK: books and edited books.
_RIS_BOOK_TYPES = {"BOOK", "EBOOK", "EDBOOK"}
# RIS types whose T2 is a journal title.
_RIS_JOURNAL_TYPES = {"JOUR", "EJOUR", "MGZN", "NEWS", "ABST", "JFULL"}


def _ris_book(rec: Dict[str, List[str]], ty: str = "") -> Book:
    def first(*tags: str) -> str:
        for t in tags:
            if rec.get(t):
                return rec[t][0]
        return ""
    authors = rec.get("AU", []) + rec.get("A1", [])
    licence, attribution = _credits_from_n1(rec.get("N1", []))
    others = [(n, role) for tag, role in _RIS_OTHER_ROLES for n in rec.get(tag, [])]
    ty = (ty or "").strip()
    # A book keeps TY BOOK (or none) as Book.kind "book"; any other type is kept as written.
    kind = "" if ty.upper() in ("", "BOOK") else ty
    journal = ""
    series = first("T2", "T3")
    if ty.upper() in _RIS_JOURNAL_TYPES:
        # JOUR / MGZN / NEWS …: T2 is the journal title, T3 the series
        journal, series = first("T2"), first("T3")
    elif kind and ty.upper() not in _RIS_BOOK_TYPES and rec.get("T2") and rec.get("T3"):
        # another type (CHAP …) that writes both: T2 is kept as the container, T3 as the series
        journal, series = first("T2"), first("T3")
    return _book(
        "ris", first("TI", "T1"), authors, first("PB"), first("PY", "Y1", "DA"), first("SN"),
        licence, attribution, others, series, first("VL"), first("ET"),
        _ris_month(first("DA")) or _ris_month(first("PY", "Y1")),
        "", "", first("LA"),
        publisher_place=first("CY"),
        description=first("AB", "N2"),
        kind=kind,
        journal=journal,
    )


# --- CSL-JSON ---------------------------------------------------------------

def _csl_author(name: Any) -> str:
    if not isinstance(name, dict):
        return str(name or "")
    if name.get("literal"):
        return str(name["literal"])
    family, given = str(name.get("family") or ""), str(name.get("given") or "")
    return f"{family}, {given}" if family and given else family or given


def _csl_people(value: Any) -> List[Any]:
    """CSL name fields are arrays. A lone string or object is one person;
    iterating a string would otherwise split it into characters."""
    if not value:
        return []
    if isinstance(value, (str, dict)):
        return [value]
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _csl_year(issued: Any) -> str:
    if not isinstance(issued, dict):
        return str(issued or "")
    parts = issued.get("date-parts")
    if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
        return str(parts[0][0])
    return str(issued.get("raw") or issued.get("literal") or "")


def _csl_month(issued: Any) -> str:
    if not isinstance(issued, dict):
        return ""
    parts = issued.get("date-parts")
    if isinstance(parts, list) and parts and isinstance(parts[0], list) and len(parts[0]) > 1:
        return str(parts[0][1])
    return ""


def _csl_subtitle(item: Dict[str, Any]) -> str:
    """The rest of ``title`` after ``title-short`` when it reads ``short : rest`` (what ``to_csl`` writes)."""
    title, short = str(item.get("title") or "").strip(), str(item.get("title-short") or "").strip()
    for sep in (_ISBD_SEP, "："):  # NDL / openBD join with " : ", Google Books with a full-width colon
        prefix = short + sep
        if short and title.startswith(prefix):
            return title[len(prefix):].strip()
    return ""


def from_csl(data: Any) -> List[Book]:
    """Books from CSL-JSON: a JSON string, one item dict, or a list of items."""
    if isinstance(data, str):
        # json.loads rejects a UTF-8 BOM in a str; sniff() and from_ris() already
        # accept one, and CLI convert of a file uses utf-8-sig.
        data = json.loads(data.lstrip("\ufeff"))
    elif isinstance(data, bytes):
        data = json.loads(data)
    items = [data] if isinstance(data, dict) else list(data or [])
    books: List[Book] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("CSL-JSON items must be objects")
        authors = [_csl_author(a) for a in _csl_people(item.get("author"))]
        others = [(_csl_author(a), role) for key, role in _CSL_OTHER_ROLES for a in _csl_people(item.get(key))]
        subtitle = _csl_subtitle(item)
        csl_type = str(item.get("type") or "").strip()
        books.append(_book(
            "csl", str(item.get("title-short") or "") if subtitle else str(item.get("title") or ""), authors, str(item.get("publisher") or ""),
            _csl_year(item.get("issued")), str(item.get("ISBN") or ""),
            str(item.get("license") or item.get("licence") or ""),
            str(item.get("note") or ""), others,
            str(item.get("collection-title") or ""), str(item.get("volume") or ""),
            str(item.get("edition") or ""), _csl_month(item.get("issued")),
            "", "", str(item.get("language") or ""),
            str(item.get("original-title") or ""),
            subtitle=subtitle,
            pages=str(item.get("number-of-pages") or ""),
            size=str(item.get("dimensions") or ""),
            publisher_place=str(item.get("publisher-place") or ""),
            series_number=str(item.get("collection-number") or ""),
            description=str(item.get("abstract") or ""),
            # "book" (or no type) stays Book.kind "book"; any other CSL type is kept as written
            kind="" if csl_type.lower() in ("", "book") else csl_type,
            journal=str(item.get("container-title") or "") if csl_type.lower() not in ("", "book") else "",
        ))
    return books


# --- dispatch ---------------------------------------------------------------

def sniff(text: str) -> str:
    """Guess ``bibtex`` / ``ris`` / ``csl`` from the first non-blank character(s)."""
    s = text.lstrip("\ufeff \t\r\n")
    if s[:1] in ("[", "{"):
        return "csl"
    ris = re.search(r"^TY  -", s, re.M)
    bib = re.search(r"^\s*@\s*[A-Za-z]+\s*[{(]", s, re.M)
    if ris and (not bib or ris.start() < bib.start()):
        return "ris"
    if bib:
        return "bibtex"
    raise ValueError("cannot tell the format (expected BibTeX, RIS or CSL-JSON)")


def loads(text: str, fmt: Optional[str] = None) -> List[Book]:
    """Parse ``text`` as ``bibtex``, ``ris`` or ``csl`` (guessed when ``fmt`` is None).

    The inverse of :func:`hondana.export.dumps` for the fields it writes
    (including licence and attribution when present);
    always returns a list, even for a single CSL object.
    """
    fmt = fmt or sniff(text)
    if fmt == "bibtex":
        return from_bibtex(text)
    if fmt == "ris":
        return from_ris(text)
    if fmt == "csl":
        return from_csl(text)
    raise ValueError(f"unknown format: {fmt!r} (expected bibtex, ris, csl)")
