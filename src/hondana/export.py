"""Export a ``Book`` to BibTeX, RIS or CSL-JSON.

These three formats are small, stable text mappings of a handful of fields
(title, people, publisher, year, series, ISBN). Existing converters — bibtexparser,
pybtex, rispy, citeproc-py, betterbib, commonmeta-py — either parse rather
than generate, pull in lxml or a full CSL processor, or want a newer Python
than hondana supports. Since hondana is dependency-free and ``Book`` is a
flat record, the exporters live here as plain functions.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Sequence, Tuple, Union

from .isbn import hyphenate
from .lookup import Book, language_tag
from .names import Name, parse_contributors, parse_names

__all__ = ["to_bibtex", "to_ris", "to_csl", "dumps", "people", "FORMATS", "RIS_LICENCE_PREFIX"]

# Contributor roles in each format. BibTeX ``translator`` / ``illustrator`` /
# ``editora`` are biblatex fields (classic BibTeX ignores them). 監修 has no
# field of its own: biblatex ``editora`` with ``editoratype = {collaborator}``,
# CSL ``editorial-director``; RIS has no tag for it or for illustrators.
_BIBTEX_ROLES = (("author", "author"), ("editor", "editor"), ("translator", "translator"),
                 ("illustrator", "illustrator"), ("supervisor", "editora"))
_RIS_ROLES = (("author", "AU"), ("editor", "A2"), ("translator", "A4"))
_CSL_ROLES = (("author", "author"), ("editor", "editor"), ("translator", "translator"),
              ("illustrator", "illustrator"), ("supervisor", "editorial-director"),
              ("contributor", "contributor"))

FORMATS = ("bibtex", "ris", "csl")

_YEAR = re.compile(r"(\d{4})")
_RIS_BREAK = re.compile(r"[\r\n]+")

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
    m = _YEAR.search(book.year or book.issued or "")
    return m.group(1) if m else ""


_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def _month(book: Book) -> int:
    """Month from ``Book.issued`` (0 if none, or if its year is not the exported one)."""
    m = re.match(r"^(\d{4})-(\d{2})$", book.issued or "")
    if not m or m.group(1) != _year(book) or not 1 <= int(m.group(2)) <= 12:
        return 0
    return int(m.group(2))


def _isbn(book: Book) -> str:
    return hyphenate(book.isbn) or book.isbn


def citation_key(book: Book) -> str:
    """ASCII-safe, unique-enough key: ``isbn`` plus the 13 digits, or a library id."""
    digits = re.sub(r"\D", "", book.isbn or "")
    if digits:
        return "isbn" + digits
    if book.jpno:
        return "jpno" + re.sub(r"\D", "", book.jpno)
    if book.ncid:
        return "ncid" + re.sub(r"[^A-Za-z0-9]", "", book.ncid)
    if book.ndl_bibid:
        return "ndl" + re.sub(r"\D", "", book.ndl_bibid)
    slug = re.sub(r"[^A-Za-z0-9]+", "", (book.title or "book"))[:24] or "book"
    return slug + (_year(book) or "")


def split_authors(author: str) -> List[str]:
    """The authors in a source author string: role words and life dates dropped,
    people with another role (訳, 編, 監修, 絵 …) left out. Authority forms come
    back as ``family, given`` (``"夏目,漱石,1867-1916"`` → ``["夏目, 漱石"]``);
    see :mod:`hondana.names`."""
    return [str(c.name) for c in parse_contributors(author) if c.role == "author"]


def people(book: Book) -> Dict[str, List[Name]]:
    """``{role: [Name, …]}`` for a book: from ``Book.contributors`` when the
    source gave roles, otherwise from the role words in ``Book.author``."""
    out: Dict[str, List[Name]] = {}
    if book.contributors:
        for name, role in book.contributors:
            for n in parse_names(name)[:1]:
                out.setdefault(role or "author", []).append(n)
    else:
        for c in parse_contributors(book.author):
            out.setdefault(c.role, []).append(c.name)
    return out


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



# biblatex / babel language identifiers for the languages we normalise to.
_LANGID = {
    "ja": "japanese", "en": "english", "zh": "chinese", "ko": "korean",
    "fr": "french", "de": "german", "es": "spanish", "it": "italian",
    "ru": "russian", "pt": "portuguese", "nl": "dutch", "la": "latin",
    "el": "greek", "ar": "arabic", "hi": "hindi", "vi": "vietnamese",
    "th": "thai",
}


def _langid(book: Book, language: str = "") -> str:
    """biblatex ``langid`` (babel name) from ``Book.language``, or the tag itself.

    ``language`` overrides it (used for ``origlanguage``).
    """
    tag = language_tag(language or book.language)
    if not tag:
        return ""
    primary = tag.split("-", 1)[0]
    return _LANGID.get(primary, tag)


def _credits(book: Book) -> tuple[str, str]:
    return (book.licence or "").strip(), (book.attribution or "").strip()


def _ris_text(value: str) -> str:
    """One RIS line: a value ends at the line break, so CR/LF become spaces."""
    return _RIS_BREAK.sub(" ", value or "").strip()



def _reading_names(book: Book) -> str:
    """Author readings, joined the way BibTeX joins authors (`` and ``).

    With ``Book.person_readings`` each exported author is looked up by name,
    so a source that reads only some people (NDL reads the translator 松岡佑子
    but not J.K. Rowling) still gives a usable ``yomi`` when every author
    exported is covered, and a translator's reading is never used for an
    author. If one author has no reading the list is left out: BibTeX needs
    one reading per author, in order, and nothing is guessed. A book with no
    author at all (editors only) uses its other people.

    Without ``person_readings`` (older records, files read back) the plain
    ``Book.author_reading`` list is used, only when it has one reading per
    name, as in :meth:`Book.sort_key`.
    """
    if book.person_readings:
        who = people(book)
        group = who.get("author") or [n for role in who for n in who[role]]
        found = [book.reading_of(str(n)) for n in group]
        return " and ".join(found) if group and all(found) else ""
    parts = [p.strip() for p in (book.author_reading or "").split(";") if p.strip()]
    names = parse_names(book.author)
    if not parts or not names:
        return " and ".join(parts)
    if len(parts) != len(names):
        return ""
    if book.contributors and len(book.contributors) == len(names):
        roles = [role or "author" for _, role in book.contributors]
    else:
        roles = [c.role for c in parse_contributors(book.author)]
    authors = [p for p, role in zip(parts, roles) if role == "author"]
    return " and ".join(authors or parts)


def _bibtex_readings(book: Book, mode: str) -> List[str]:
    mode = (mode or "").strip()
    if not mode:
        return []
    if mode not in ("yomi", "biblatex"):
        raise ValueError(f"readings must be 'yomi' or 'biblatex', not {mode!r}")
    out: List[str] = []
    authors = _reading_names(book)
    title = (book.title_reading or "").strip()
    if mode == "yomi":
        if authors:
            out.append(_bibtex_field("yomi", authors))
    else:
        if authors:
            out.append(_bibtex_field("sortname", authors))
        if title:
            out.append(_bibtex_field("sorttitle", title))
    return out


def _title_parts(book: Book) -> Tuple[str, str]:
    """``(main title, subtitle)``; the subtitle is empty unless ``Book.subtitle`` is set and
    ``title`` really is ``main : sub``."""
    main = book.main_title
    return (main, book.subtitle.strip()) if main != book.title else (book.title, "")


# BibTeX entry types whose container is a book (``booktitle``), not a journal.
_BIBTEX_IN_BOOK = {"inproceedings", "conference", "incollection", "inbook"}


def is_book(book: Book) -> bool:
    """Whether ``Book.kind`` is a book (``book`` / ``BOOK``, the default)."""
    return (book.kind or "book").strip().lower() in ("", "book")


def to_bibtex(book: Book, *, readings: str = "") -> str:
    """Render one book as a UTF-8 BibTeX ``@book`` entry.

    A record read back by :func:`hondana.loads` with another ``Book.kind``
    is written as that entry type, with ``Book.journal`` as ``journal``
    (``booktitle`` for ``@inproceedings`` and the other in-book types).
    ``Book.description`` is written as biblatex ``abstract``.

    ``readings`` is off by default, so the entry is unchanged from 0.5.0.
    ``"yomi"`` adds pBibTeX's ``yomi`` (the author reading, for jplain /
    jalpha 五十音順 sorting). ``"biblatex"`` adds ``sortname`` / ``sorttitle``
    instead. Both use the source readings on the book; nothing is guessed
    or converted. Unknown values raise ``ValueError``.
    """
    main, sub = _title_parts(book)
    fields = [_bibtex_field("title", main)] if book.title else []
    if sub:  # biblatex; classic BibTeX styles ignore it
        fields.append(_bibtex_field("subtitle", sub))
    if book.original_title:  # biblatex: the title of a translated work in its own language
        fields.append(_bibtex_field("origtitle", book.original_title))
        origlang = _langid(book, book.original_language)
        if origlang:
            fields.append(_bibtex_field("origlanguage", origlang))
    who = people(book)
    for role, key in _BIBTEX_ROLES:
        if who.get(role):
            fields.append(_bibtex_field(key, " and ".join(str(n) for n in who[role])))
            if key == "editora":
                fields.append(_bibtex_field("editoratype", "collaborator"))
    kind = "book" if is_book(book) else book.kind.strip()
    if book.journal and not is_book(book):
        fields.append(_bibtex_field("booktitle" if kind.lower() in _BIBTEX_IN_BOOK else "journal", book.journal))
    for key, value in (("series", book.series), ("number", book.series_number),
                       ("volume", book.volume), ("edition", book.edition)):
        if value and not (key == "number" and not is_book(book)):
            fields.append(_bibtex_field(key, value))
    if book.publisher:
        fields.append(_bibtex_field("publisher", book.publisher))
    if book.publisher_place:  # BibTeX ``address`` (biblatex reads it as ``location``)
        fields.append(_bibtex_field("address", book.publisher_place))
    year = _year(book)
    if year:
        fields.append(_bibtex_field("year", year))
    month = _month(book)
    if month:  # the standard macro (jan … dec), understood by BibTeX and biblatex
        fields.append(f"  month = {_MONTHS[month - 1]}")
    if book.pages:  # biblatex
        fields.append(_bibtex_field("pagetotal", str(book.pages)))
    isbn = _isbn(book)
    if isbn:
        fields.append(_bibtex_field("isbn", isbn))
    langid = _langid(book)
    if langid:
        fields.append(_bibtex_field("langid", langid))
    fields.extend(_bibtex_readings(book, readings))
    licence, attribution = _credits(book)
    if licence:
        fields.append(_bibtex_field("copyright", licence))
    if attribution:
        fields.append(_bibtex_field("note", attribution))
    if book.description:  # biblatex
        fields.append(_bibtex_field("abstract", book.description))
    body = ",\n".join(fields)
    return f"@{kind}{{{citation_key(book)},\n{body}\n}}\n"


def to_ris(book: Book) -> str:
    """Render one book as a RIS record (``TY BOOK`` … ``ER``).

    RIS has no tag for the original title of a translation, so
    ``Book.original_title`` is not written here (BibTeX and CSL have it), nor
    is the subtitle (``TI`` keeps the whole title) or the page count. There is
    no tag for the series number either: ``T2`` keeps ``Book.series``, which
    already holds the number (``岩波新書 新赤版 ; 1994``).
    """
    lines = ["TY  - BOOK" if is_book(book) else f"TY  - {_ris_text(book.kind)}"]
    if book.title:
        lines.append(f"TI  - {_ris_text(book.title)}")
    who = people(book)
    for role, tag in _RIS_ROLES:
        for n in who.get(role, []):
            lines.append(f"{tag}  - {_ris_text(str(n))}")
    if is_book(book) or not book.journal:
        if book.series:
            lines.append(f"T2  - {_ris_text(book.series)}")
    else:  # a journal record read back: T2 is the journal, T3 the series
        lines.append(f"T2  - {_ris_text(book.journal)}")
        if book.series:
            lines.append(f"T3  - {_ris_text(book.series)}")
    for tag, value in (("VL", book.volume), ("ET", book.edition)):
        if value:
            lines.append(f"{tag}  - {_ris_text(value)}")
    if book.publisher:
        lines.append(f"PB  - {_ris_text(book.publisher)}")
    if book.publisher_place:
        lines.append(f"CY  - {_ris_text(book.publisher_place)}")
    year = _year(book)
    if year:
        lines.append(f"PY  - {year}")
    month = _month(book)
    if month:
        lines.append(f"DA  - {year}/{month:02d}")
    isbn = _isbn(book)
    if isbn:
        lines.append(f"SN  - {isbn}")
    if book.language:
        tag = language_tag(book.language) or book.language
        lines.append(f"LA  - {_ris_text(tag)}")
    if book.description:  # one line: a RIS value ends at the line break
        lines.append("AB  - " + " ".join(book.description.split()))
    licence, attribution = _credits(book)
    if attribution:
        for line in attribution.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            lines.append(f"N1  - {_ris_text(line)}" if line.strip() else "N1  - ")
    if licence:
        lines.append(f"N1  - {RIS_LICENCE_PREFIX}{_ris_text(licence)}")
    lines.append("ER  - ")
    return "\n".join(lines) + "\n"


def to_csl(book: Book) -> Dict[str, Any]:
    """Return one book as a CSL-JSON item (a plain dict, not a string)."""
    item: Dict[str, Any] = {"id": citation_key(book), "type": "book" if is_book(book) else book.kind.strip()}
    if book.journal and not is_book(book):
        item["container-title"] = book.journal
    if book.title:
        item["title"] = book.title
        main, sub = _title_parts(book)
        if sub:  # CSL has no subtitle: the full title stays, the main title is title-short
            item["title-short"] = main
    if book.original_title:
        item["original-title"] = book.original_title
    who = people(book)
    for role, key in _CSL_ROLES:
        if who.get(role):
            item[key] = [_csl_name(n) for n in who[role]]
    for key, value in (("collection-title", book.series), ("collection-number", book.series_number),
                       ("volume", book.volume), ("edition", book.edition)):
        if value:
            item[key] = value
    if book.publisher:
        item["publisher"] = book.publisher
    if book.publisher_place:
        item["publisher-place"] = book.publisher_place
    if book.pages:
        item["number-of-pages"] = str(book.pages)
    if book.size:
        item["dimensions"] = book.size
    year = _year(book)
    if year:
        month = _month(book)
        item["issued"] = {"date-parts": [[int(year), month] if month else [int(year)]]}
    isbn = _isbn(book)
    if isbn:
        item["ISBN"] = isbn
    if book.language:
        tag = language_tag(book.language) or book.language
        item["language"] = tag
    if book.description:
        item["abstract"] = book.description
    licence, attribution = _credits(book)
    if licence:
        item["license"] = licence
    if attribution:
        item["note"] = attribution
    return item


def dumps(books: Union[Book, Iterable[Book]], fmt: str, *, readings: str = "") -> str:
    """Serialise one book or a sequence to ``bibtex``, ``ris`` or ``csl``.

    CSL-JSON is a single object for one book and a JSON array for many,
    matching the CLI's existing JSON behaviour. ``readings`` is passed to
    :func:`to_bibtex` and is only valid for ``bibtex``.
    """
    if fmt not in FORMATS:
        raise ValueError(f"unknown format: {fmt!r} (expected {', '.join(FORMATS)})")
    if readings and fmt != "bibtex":
        raise ValueError(f"readings is only used with bibtex, not {fmt!r}")
    items: Sequence[Book] = [books] if isinstance(books, Book) else list(books)
    if fmt == "bibtex":
        return "".join(to_bibtex(b, readings=readings) for b in items)
    if fmt == "ris":
        return "\n".join(to_ris(b) for b in items)
    payload: Union[Dict[str, Any], List[Dict[str, Any]]] = to_csl(items[0]) if len(items) == 1 else [to_csl(b) for b in items]
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
