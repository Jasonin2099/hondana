"""ISBN lookup with source fallback: openBD → NDL Search → Google Books → Open Library.

CiNii Books is available as an optional extra source (``order=(..., "cinii")``).

Each source is tried on its own; one timing out never skips the rest.
``lookup(..., merge=True)`` queries every source and fills missing fields;
``lookup()`` (even without ``merge``) asks NDL once more when the first
source has no contributor roles, and fills every missing field from that
NDL response. ISBN lookups at NDL use SRU (so the book's language is
filled in), and so does title search (OpenSearch only as a fallback when
SRU fails). openBD ONIX ``Language`` also fills ``Book.language`` /
``original_language``.
``lookup_id()`` looks a book up by JP番号, NDLBibID or NCID when there is no ISBN.
``lookup_many()`` batches ISBNs with an optional ``rate`` limit.
``search()`` looks up a title or author (no ISBN) via NDL Search and
Open Library (Japan Search on request: ``sources=(..., "jpsearch")``,
see :mod:`hondana.jpsearch`), and ranks hits with ``fold()``. No third-party dependencies
— pass your own ``fetch`` to use httpx/requests, add caching, or stub
the network in tests.
"""
from __future__ import annotations

import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .ccode import CCode, decode_ccode
from .ndc import NdcClass, ndc_class
from .isbn import to_isbn13
from .fold import fold, gojuon_key, width
from .names import parse_contributors, parse_names

__all__ = ["Book", "RateLimited", "issued_month", "language_tag", "lookup", "lookup_id", "lookup_many", "search", "SOURCES", "Fetch", "urllib_fetch", "cached"]

# fetch(url, params, timeout) -> (status_code, body_text)
Fetch = Callable[[str, Dict[str, Any], float], Tuple[int, str]]
Source = Callable[[str, Fetch], "Optional[Book]"]

USER_AGENT = "hondana (+https://github.com/Jasonin2099/hondana)"


def urllib_fetch(url: str, params: "dict[str, Any]", timeout: float) -> "tuple[int, str]":
    q = url + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(q, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def cached(
    fetch: Fetch = urllib_fetch,
    *,
    ttl: float = 3600,
    maxsize: int = 512,
    clock: Callable[[], float] = time.monotonic,
) -> Fetch:
    """Wrap ``fetch`` with a small in-memory TTL cache.

    Only ``200`` and ``404`` answers are kept (a book that isn't there is worth
    remembering too); errors and other statuses always go to the network again.
    When full, the entry closest to expiry is dropped. Safe to share between threads.

        lookup(isbn, fetch=cached(ttl=600))
    """
    store: "dict[tuple[str, tuple[tuple[str, str], ...]], tuple[float, tuple[int, str]]]" = {}
    lock = threading.Lock()

    def wrapped(url: str, params: "dict[str, Any]", timeout: float) -> "tuple[int, str]":
        key = (url, tuple(sorted((str(k), str(v)) for k, v in (params or {}).items())))
        now = clock()
        with lock:
            hit = store.get(key)
            if hit and hit[0] > now:
                return hit[1]
        res = fetch(url, params, timeout)
        if res[0] in (200, 404):
            with lock:
                if len(store) >= maxsize and key not in store:
                    for k in [k for k, (exp, _) in store.items() if exp <= now] or [min(store, key=lambda k: store[k][0])]:
                        del store[k]
                store[key] = (now + ttl, res)
        return res

    return wrapped


_PERSON_SEP = re.compile(r"[\s,、，・･.]+")


def _person_key(name: str) -> str:
    """A person's name with spaces, commas and dots dropped and folded, for matching."""
    return _PERSON_SEP.sub("", fold(name or ""))


@dataclass
class Book:
    isbn: str
    title: str = ""
    author: str = ""
    publisher: str = ""
    year: str = ""
    cover: str = ""
    source: str = ""
    #: Japanese C-code (4 digits, no leading ``C``), from openBD when present.
    ccode: str = ""
    #: NDC class mark, from openBD ``hanmoto.ndccode`` when present.
    ndc: str = ""
    #: The source's response body, only filled in by ``lookup(..., raw=True)``.
    raw: Optional[str] = field(default=None, repr=False, compare=False)
    #: Licence of the metadata when the source states one per record
    #: (Japan Search: ``cc0``, ``cc-by``, …); empty for the other sources.
    licence: str = ""
    #: Credit line to show with this record when the source asks for one
    #: (Japan Search, see :func:`hondana.jpsearch.attribution`).
    attribution: str = ""
    #: ``(name, role)`` pairs when the source states roles (NDL 責任表示,
    #: openBD ONIX ``ContributorRole``). Roles are the keys of
    #: :data:`hondana.names.ROLES` (``author``, ``editor``, ``translator``,
    #: ``supervisor``, ``illustrator``, ``contributor``). ``author`` stays the
    #: source's plain string; the exporters prefer this list when it is set.
    contributors: List[Tuple[str, str]] = field(default_factory=list)
    #: Title reading in katakana as the source gives it (NDL
    #: ``dcndl:titleTranscription``, openBD ONIX ``collationkey``). Never guessed.
    title_reading: str = ""
    #: Author readings from the source, ``"; "`` between people, life dates dropped.
    author_reading: str = ""
    #: Series (叢書名 / レーベル: 岩波文庫, 新潮文庫 …), volume (巻次) and
    #: edition (版) as the source writes them.
    series: str = ""
    volume: str = ""
    edition: str = ""
    #: Publication date to the month, ``YYYY-MM`` (``2003-06``), when the
    #: source gives one (openBD ``pubdate`` ``200306``, NDL ``2003.6``).
    #: ``year`` is unchanged.
    issued: str = ""
    #: Library identifiers the sources already send: JP番号 (JPNO, the
    #: national bibliography number), NDL's bibliographic ID and NCID
    #: (CiNii Books / NACSIS-CAT). Not exported to BibTeX / RIS / CSL — none
    #: of them has a standard field there.
    jpno: str = ""
    ndl_bibid: str = ""
    ncid: str = ""
    #: Book language as BCP 47 (``ja``, ``en``, ``zh-CN``). From NDL
    #: ``dcterms:language`` (ISO 639-2 ``jpn``), Google Books ``language``,
    #: or openBD ONIX ``Language`` with ``LanguageRole`` 01.
    language: str = ""
    #: Original title of a translated work (NDL ``dcterms:description``
    #: 「原タイトル: …」) and the language it was written in (NDL
    #: ``dcndl:originalLanguage``, or openBD ONIX ``LanguageRole`` 02,
    #: BCP 47). Never guessed; empty for books the source does not mark
    #: as translations.
    original_title: str = ""
    original_language: str = ""
    #: ``(name, reading)`` for each person the source gave a reading for (NDL
    #: ``foaf:Agent`` + ``dcndl:transcription``, openBD ONIX ``PersonName``
    #: + ``collationkey``). Unlike ``author_reading`` — a plain list that
    #: cannot be matched to names when the source reads only some people —
    #: this says whose reading it is; see :meth:`reading_of`. Names are written
    #: as in ``contributors``. People the source has no reading for are absent.
    person_readings: List[Tuple[str, str]] = field(default_factory=list)
    #: NDL ``dcterms:extent`` as written (``237p ; 21cm``; NDL OpenSearch sends
    #: it as ``dc:extent``), the page count
    #: when it is a plain ``Np`` (``xii, 237p`` and multi-volume sets leave
    #: it 0), and the size (``21cm``). NDL SRU fills all three. openBD (ONIX
    #: ``Extent``), Open Library (``number_of_pages`` or a plain ``N p.``) and
    #: Google Books (``pageCount``) fill ``pages`` only; Open Library also sends
    #: ``pagination`` as ``extent``. openBD and Google Books leave ``extent`` empty.
    extent: str = ""
    pages: int = 0
    size: str = ""
    #: Place of publication: NDL ``dcndl:location`` of the first publisher
    #: (``東京``), or Open Library ``publish_places`` (the first one).
    publisher_place: str = ""
    #: The part of ``title`` after the ISBD `` : `` separator (NDL writes
    #: ``リーダブルコード : より良いコードを書くための…``). ``title`` keeps the
    #: full text; see :attr:`main_title`. Set from NDL records unless
    #: ``split_subtitle=False``. openBD (ONIX ``Subtitle``, or a summary title
    #: already in the ISBD form) and Google Books (``subtitle``) set it too; the
    #: other sources leave it empty.
    subtitle: str = ""
    #: The number within the series (新書 / 文庫 numbers: ``1994``, ``む-5-29``),
    #: the part of ``series`` after the ISBD `` ; ``. ``series`` keeps the
    #: joined string (``岩波新書 新赤版 ; 1994``). From NDL ``dcndl:seriesTitle``
    #: and openBD ``summary.volume`` (ONIX ``Collection`` ``PartNumber``).
    series_number: str = ""
    #: Reading of the series name as NDL gives it (``dcndl:transcription`` inside
    #: ``dcndl:seriesTitle`` in SRU, ``dcndl:seriesTitleTranscription`` in
    #: OpenSearch), kept as written, e.g. ``イワナミ シンショ シンアカバン ; 1994``.
    #: Never guessed;
    #: openBD leaves it empty. JSON output only, no citation format has a field.
    series_reading: str = ""
    #: Book format (判型) from openBD: ONIX ``ProductFormDetail`` (JPO code list
    #: 175) as a short name — ``B108`` → ``A5``, ``B109`` → ``B5``, ``B111`` →
    #: ``文庫``, ``B112`` → ``新書``, ``B119`` → ``四六判`` …; a code without a
    #: Japanese format name is kept as the code. When ONIX has no code,
    #: ``hanmoto.hankeidokuji`` as written (``新書判``). Not a measure: NDL's
    #: ``21cm`` stays in :attr:`size`.
    format: str = ""
    #: Description from openBD ONIX ``CollateralDetail.TextContent``: TextType
    #: 03 (description), else 02 (short description), preferring the text for
    #: all audiences (``ContentAudience`` 00). The publisher's own text, as
    #: written. Exported as ``abstract`` (BibTeX / biblatex, CSL) and RIS ``AB``.
    description: str = ""
    #: Table of contents from openBD ONIX ``TextContent`` TextType 04, as
    #: written (line breaks kept). JSON output only.
    toc: str = ""
    #: Entry type of a record read back by :func:`hondana.loads`: the BibTeX
    #: entry type (``article``), the RIS ``TY`` (``JOUR``) or the CSL ``type``
    #: (``article-journal``), as written. ``book`` for books and for every
    #: lookup result. The exporters write a non-book type back as it is.
    kind: str = "book"
    #: Journal name of a journal article read back by :func:`hondana.loads`
    #: (BibTeX ``journal`` / ``journaltitle``, RIS ``JOUR`` ``T2``, CSL
    #: ``container-title`` of an ``article-*`` item). Empty for books.
    journal: str = ""

    def __bool__(self) -> bool:
        return bool(self.title)

    @property
    def main_title(self) -> str:
        """``title`` without ``subtitle``, or the whole ``title`` when there is none.

        >>> Book("", "リーダブルコード : より良いコードを書くための…", subtitle="より良いコードを書くための…").main_title
        'リーダブルコード'
        """
        sub = (self.subtitle or "").strip()
        if sub and self.title.endswith(sub):
            head = self.title[: -len(sub)].rstrip()
            if head[-1:] in (":", "：") and head[:-1].strip():
                return head[:-1].strip()
        return self.title

    @property
    def ccode_info(self) -> Optional[CCode]:
        """``ccode`` decoded into 販売対象 / 発行形態 / 内容 labels, or ``None``."""
        return decode_ccode(self.ccode)

    @property
    def ndc_info(self) -> Optional[NdcClass]:
        """``ndc`` with the label of its main class (0 総記 … 9 文学), or ``None``."""
        return ndc_class(self.ndc)

    def to_dict(self) -> Dict[str, Any]:
        """Fields as a dict. When ``ccode`` decodes, ``ccode_labels`` holds the
        audience / form / subject / detail labels; when ``ndc`` parses,
        ``ndc_class`` holds its main class and labels (neither is part of the
        dataclass). ``licence`` and ``attribution`` appear only when set."""
        d: Dict[str, Any] = asdict(self)
        if d["raw"] is None:
            del d["raw"]
        for k in ("licence", "attribution"):
            if not d[k]:
                del d[k]
        for k in ("title_reading", "author_reading", "series", "volume", "edition", "issued",
                  "jpno", "ndl_bibid", "ncid", "language", "original_title", "original_language",
                  "extent", "pages", "size", "publisher_place", "subtitle",
                  "series_number", "series_reading", "format", "description", "toc", "journal"):
            if not d[k]:
                del d[k]
        # ``kind`` / ``journal`` are JSON only for records that are not books
        # (``BOOK`` / ``Book`` count as books, as the exporters treat them).
        if (self.kind or "book").strip().lower() in ("", "book"):
            d.pop("kind", None)
            d.pop("journal", None)
        if self.contributors:
            d["contributors"] = [{"name": n, "role": r} for n, r in self.contributors]
        else:
            del d["contributors"]
        if self.person_readings:
            d["person_readings"] = [{"name": n, "reading": r} for n, r in self.person_readings]
        else:
            del d["person_readings"]
        info = self.ccode_info
        if info is not None:
            d["ccode_labels"] = {k: v for k, v in info._asdict().items() if k != "code"}
        ndc = self.ndc_info
        if ndc is not None:
            d["ndc_class"] = {"main": ndc.main, "label": ndc.label, "label_en": ndc.label_en}
        return d

    def reading_of(self, name: str) -> str:
        """The source's reading of one person, or ``""``.

        ``name`` is matched against ``person_readings`` ignoring spaces,
        commas, middle dots and full / half-width or old / new character
        forms, so ``"夏目漱石"`` finds ``"夏目, 漱石"``. Only the readings the
        source gave are returned; nothing is guessed.

        >>> b = Book("", "x", person_readings=[("松岡, 佑子", "マツオカ, ユウコ")])
        >>> b.reading_of("松岡佑子"), b.reading_of("Rowling, J. K")
        ('マツオカ, ユウコ', '')
        """
        key = _person_key(name)
        if not key:
            return ""
        for person, reading in self.person_readings:
            if _person_key(person) == key:
                return reading
        return ""

    def _first_author(self) -> str:
        """The first person who is an author (else the first person), as written."""
        if self.contributors:
            people = [n for n, role in self.contributors if (role or "author") == "author"]
            return people[0] if people else self.contributors[0][0]
        found = parse_contributors(self.author)
        authors = [c for c in found if c.role == "author"]
        pick = authors or found
        return str(pick[0].name) if pick else ""

    def sort_key(self, by: str = "title") -> Tuple[Any, ...]:
        """Key for 五十音順 lists: ``sorted(books, key=Book.sort_key)``.

        >>> a = Book("", "吾輩は猫である", title_reading="ワガハイ ワ ネコ デ アル")
        >>> b = Book("", "坊っちゃん", title_reading="ボッチャン")
        >>> [x.title for x in sorted([a, b], key=Book.sort_key)]
        ['坊っちゃん', '吾輩は猫である']

        Uses the source's readings (``title_reading``, ``author_reading``)
        and falls back to the written title / author, folded with
        :func:`hondana.fold.gojuon_key` (kanji without a reading sort after
        kana). ``by="author"`` sorts by author, then title: with
        ``person_readings`` the first author's own reading (never a
        translator's); without it, the first reading when the source read
        everyone.
        """
        title = gojuon_key(self.title_reading or self.title)
        if by == "title":
            return title + (self.isbn,)
        if by == "author":
            if self.person_readings:
                who = self._first_author()
                return gojuon_key(self.reading_of(who) or who) + title + (self.isbn,)
            names = parse_names(self.author)
            readings = [r for r in self.author_reading.split("; ") if r]
            # NDL sometimes reads only some of the people; then a reading
            # could belong to someone else, so the written name is used.
            first = readings[0] if readings and len(readings) == len(names) else (str(names[0]) if names else "")
            return gojuon_key(first) + title + (self.isbn,)
        if by == "series":
            number = self.series_number or series_number_of(self.series)
            # the reading carries the number too ("… ; 1994"); order by the name,
            # then by the number as a number (9 before 10)
            name = _without_series_number(self.series_reading or self.series, number)
            series = gojuon_key(name)
            # books without a series go last
            return (0 if self.series else 1,) + series + (_series_number_key(number),) + title + (self.isbn,)
        raise ValueError(f"sort_key: by must be 'title', 'author' or 'series', not {by!r}")

    def to_bibtex(self, *, readings: str = "") -> str:
        from .export import to_bibtex
        return to_bibtex(self, readings=readings)

    def to_ris(self) -> str:
        from .export import to_ris
        return to_ris(self)

    def to_csl(self) -> Dict[str, Any]:
        from .export import to_csl
        return to_csl(self)


_ISSUED = re.compile(r"(?<!\d)(\d{4})(?:[.\-/年]\s*(\d{1,2})(?!\d)|(\d{2})(?:\d{2})?(?!\d))")



# ISO 639-2 (bibliographic and terminological) → BCP 47 primary subtag.
# Only the codes Japanese book sources actually send, plus a few neighbours.
_ISO639_2 = {
    "jpn": "ja", "eng": "en", "chi": "zh", "zho": "zh", "kor": "ko",
    "fre": "fr", "fra": "fr", "ger": "de", "deu": "de", "spa": "es",
    "ita": "it", "rus": "ru", "por": "pt", "dut": "nl", "nld": "nl",
    "lat": "la", "gre": "el", "ell": "el", "ara": "ar", "hin": "hi",
    "vie": "vi", "tha": "th", "may": "ms", "msa": "ms", "chi": "zh",
    "tib": "bo", "bod": "bo", "per": "fa", "fas": "fa", "slo": "sk",
    "slk": "sk", "cze": "cs", "ces": "cs", "wel": "cy", "cym": "cy",
    "ice": "is", "isl": "is", "chi": "zh", "und": "",
}
_LANG_NAMES = {
    "japanese": "ja", "english": "en", "chinese": "zh", "korean": "ko",
    "french": "fr", "german": "de", "spanish": "es", "italian": "it",
    "russian": "ru", "portuguese": "pt", "dutch": "nl", "latin": "la",
    "greek": "el", "arabic": "ar", "hindi": "hi", "vietnamese": "vi",
    "thai": "th",
}


def language_tag(text: str) -> str:
    """Normalise a source language value to a BCP 47 tag, or ``""``.

    NDL sends ISO 639-2 (``jpn``), Google Books ISO 639-1 or a regional
    tag (``ja``, ``zh-CN``). Names such as ``Japanese`` (RIS / some BibTeX)
    and babel/polyglossia ids (``japanese``) are accepted too.

    >>> language_tag("jpn")
    'ja'
    >>> language_tag("zh-CN")
    'zh-CN'
    >>> language_tag("Japanese")
    'ja'
    """
    raw = (text or "").strip()
    if not raw:
        return ""
    token = raw.replace("_", "-")
    if "/" in token:
        token = token.rstrip("/").rsplit("/", 1)[-1]
    token = token.strip().lower()
    if token in _LANG_NAMES:
        return _LANG_NAMES[token]
    if token in _ISO639_2:
        return _ISO639_2[token]
    parts = token.split("-")
    primary = parts[0]
    if len(primary) == 3 and primary.isalpha():
        primary = _ISO639_2.get(primary, "")
        if not primary:
            return ""
    elif not (len(primary) == 2 and primary.isalpha()):
        return ""
    out = [primary]
    for sub in parts[1:]:
        if len(sub) == 2 and sub.isalpha():
            out.append(sub.upper())      # region: zh-CN
        elif len(sub) == 4 and sub.isalpha():
            out.append(sub.title())      # script: zh-Hans
        else:
            out.append(sub)
    return "-".join(out)


def _ndl_language(item: str) -> str:
    """First usable language tag in an NDL item (``dcterms:language`` / ``dc:language``)."""
    for m in re.finditer(
        r"<(?:dcterms:language|dc:language)[^>]*>([^<]+)</(?:dcterms:language|dc:language)>",
        item,
    ):
        tag = language_tag(html.unescape(m.group(1)))
        if tag:
            return tag
    return ""


def issued_month(text: str) -> str:
    """``YYYY-MM`` from the date forms book sources use, or ``""``.

    >>> [issued_month(x) for x in ("200306", "20030610", "2003.6", "2003-06-10", "2003年6月", "2003", "2003.13")]
    ['2003-06', '2003-06', '2003-06', '2003-06', '2003-06', '', '']
    """
    m = _ISSUED.search(text or "")
    if not m:
        return ""
    month = int(m.group(2) or m.group(3) or 0)
    return f"{m.group(1)}-{month:02d}" if 1 <= month <= 12 else ""


def _https(u: str) -> str:
    return u.replace("http://", "https://", 1) if u else ""


def _as_list(v: Any) -> list[Any]:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _openbd_classifiers(payload: "dict[str, Any]") -> "tuple[str, str]":
    """Return ``(ccode, ndc)`` from an openBD record.

    C-code is ONIX subject scheme 78 (Japanese book trade C-Code), with
    ``hanmoto.ccode`` as a fallback. NDC is ``hanmoto.ndccode`` (not ONIX
    scheme 79, which is the bookseller genre code). A leading ``C`` on the
    C-code, if present, is dropped.
    """
    ccode = ""
    subjects = ((payload.get("onix") or {}).get("DescriptiveDetail") or {}).get("Subject")
    for s in _as_list(subjects):
        if not isinstance(s, dict):
            continue
        scheme = str(s.get("SubjectSchemeIdentifier") or "").strip()
        code = str(s.get("SubjectCode") or "").strip()
        if scheme == "78" and code and not ccode:
            ccode = code[1:] if code[:1] in "CcＣｃ" else code
    han = payload.get("hanmoto") or {}
    ndc = ""
    if isinstance(han, dict):
        ndc = str(han.get("ndccode") or han.get("ndc") or "").strip()
        if not ccode:
            raw = str(han.get("ccode") or han.get("c_code") or "").strip()
            if raw:
                ccode = raw[1:] if raw[:1] in "CcＣｃ" else raw
    return ccode, ndc


def _openbd(isbn: str, fetch: Fetch) -> Optional[Book]:
    st, body = fetch("https://api.openbd.jp/v1/get", {"isbn": isbn}, 8)
    if st != 200:
        return None
    d = (json.loads(body or "null") or [None])[0]
    if not d:
        return None
    s = d.get("summary") or {}
    if not s.get("title"):
        return None
    ccode, ndc = _openbd_classifiers(d)
    title, subtitle = _openbd_title(str(s.get("title") or ""), d)
    language, original_language = _openbd_languages(d)
    return Book(
        isbn, title, s.get("author", ""), s.get("publisher", ""),
        (s.get("pubdate") or "")[:4], _https(s.get("cover", "")), "openBD",
        ccode=ccode, ndc=ndc, contributors=_openbd_contributors(d),
        title_reading=_openbd_title_reading(d), author_reading=_openbd_author_reading(d),
        person_readings=_openbd_person_readings(d),
        **_openbd_series(s), edition=_openbd_edition(d), issued=issued_month(str(s.get("pubdate") or "")),
        pages=_openbd_pages(d), subtitle=subtitle,
        format=_openbd_format(d), description=_openbd_text(d, ("03", "02")), toc=_openbd_text(d, ("04",)),
        language=language, original_language=original_language,
    )


def _openbd_series(summary: "dict[str, Any]") -> "dict[str, str]":
    """``series`` / ``volume`` from an openBD summary.

    openBD's ``summary.volume`` is the number *within the series* (ONIX
    ``Collection`` ``PartNumber``: 新書 numbers like ``1994``, 文庫 numbers like
    ``む-5-29``), not the book's own volume. It is joined to the series name
    in the ISBD form NDL also uses (``岩波新書 新赤版 ; 1994``) and ``volume``
    stays empty. A number without a series name is kept as ``volume``.
    ``series_number`` is that number on its own (or the `` ; `` part of a
    series written with it already); a number kept as ``volume`` is not one.
    """
    series = str(summary.get("series") or "").strip()
    number = str(summary.get("volume") or "").strip()
    if not number:
        return {"series": series, "volume": "", "series_number": series_number_of(series)}
    if not series:
        return {"series": "", "volume": number, "series_number": ""}
    if series.endswith(number) and series[: -len(number)].rstrip().endswith(";"):
        return {"series": series, "volume": "", "series_number": number}
    return {"series": f"{series} ; {number}", "volume": "", "series_number": number}


# ONIX code list 175 (Product Form Detail), the Japanese format codes of the
# JPO list, as short names. Codes not listed here are kept as the code.
_OPENBD_FORMATS = {
    "B108": "A5", "B109": "B5", "B110": "B6", "B111": "文庫", "B112": "新書",
    "B119": "四六判", "B120": "四六判変形", "B121": "A4", "B122": "A4変形",
    "B123": "A5変形", "B124": "B5変形", "B125": "B6変形", "B126": "AB判",
    "B127": "B7", "B128": "菊判", "B129": "菊判変形", "B130": "B4", "B134": "A5",
    "B141": "B4変形",
}


def _openbd_format(payload: "dict[str, Any]") -> str:
    """判型 of an openBD record: ONIX ``ProductFormDetail`` (list 175), else ``hanmoto.hankeidokuji``."""
    dd = (payload.get("onix") or {}).get("DescriptiveDetail") or {}
    if isinstance(dd, dict):
        for code in _as_list(dd.get("ProductFormDetail")):
            if isinstance(code, dict):
                code = code.get("content")
            code = str(code or "").strip().upper()
            if code:
                return _OPENBD_FORMATS.get(code, code)
    han = payload.get("hanmoto") or {}
    if isinstance(han, dict):
        return str(han.get("hankeidokuji") or "").strip()
    return ""


def _openbd_text_value(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("content")
    if isinstance(value, list):
        value = "\n".join(str(v) for v in value if isinstance(v, (str, int, float)))
    return str(value).strip() if isinstance(value, (str, int, float)) else ""


def _openbd_text(payload: "dict[str, Any]", types: "tuple[str, ...]") -> str:
    """ONIX ``CollateralDetail.TextContent`` of the first ``TextType`` in ``types`` that has text.

    For one type, a text for all audiences (``ContentAudience`` 00) wins over
    one for a restricted audience.
    """
    cd = (payload.get("onix") or {}).get("CollateralDetail") or {}
    items = [t for t in _as_list(cd.get("TextContent") if isinstance(cd, dict) else None) if isinstance(t, dict)]
    for want in types:
        same = [t for t in items if str(t.get("TextType") or "").strip().zfill(2) == want]
        same.sort(key=lambda t: str(t.get("ContentAudience") or "00").strip().zfill(2) != "00")
        for t in same:
            text = _openbd_text_value(t.get("Text"))
            if text:
                return text
    return ""


def _openbd_onix_subtitle(payload: "dict[str, Any]") -> str:
    """ONIX ``TitleElement.Subtitle`` of the main title (``TitleType`` 01), or ``""``.

    openBD writes it as ``{"content": …, "collationkey": …}``; a plain string is accepted too.
    """
    dd = (payload.get("onix") or {}).get("DescriptiveDetail") or {}
    for td in _as_list(dd.get("TitleDetail") if isinstance(dd, dict) else None):
        if not isinstance(td, dict) or str(td.get("TitleType") or "01").strip() not in ("01", "1"):
            continue
        for el in _as_list(td.get("TitleElement")):
            sub = el.get("Subtitle") if isinstance(el, dict) else None
            text = sub.get("content") if isinstance(sub, dict) else sub
            text = " ".join(str(text or "").split())
            if text:
                return text
    return ""


def _openbd_title(title: str, payload: "dict[str, Any]") -> "tuple[str, str]":
    """``(title, subtitle)`` of an openBD record, matching what NDL gives.

    openBD's summary title is sometimes already ISBD ``main : sub`` (the
    subtitle is then the part after `` : ``). When it is only the main title
    and ONIX has a ``Subtitle``, the title is written ``main : sub`` and the
    subtitle kept, so :attr:``Book.main_title`` and the exporters behave as for
    NDL. A subtitle that cannot be told apart in the title (it is already
    inside it behind another separator) is not set.
    """
    sub = _split_subtitle(title)
    if sub:
        return title, sub
    onix = _openbd_onix_subtitle(payload)
    if not onix or not title.strip():
        return title, ""
    if onix in title:  # already part of the summary title in some other form
        return title, onix if Book("", title, subtitle=onix).main_title != title else ""
    return f"{title.strip()}{_ISBD_SEP}{onix}", onix


def _openbd_languages(payload: "dict[str, Any]") -> "tuple[str, str]":
    """``(language, original_language)`` from ONIX ``DescriptiveDetail.Language``.

    ``LanguageRole`` 01 is the language of the text (``Book.language``);
    02 is the original language of a translation (``Book.original_language``).
    Codes go through :func:`language_tag` (``jpn`` → ``ja``). The first usable
    code of each role wins. A missing role is treated as 01.
    """
    dd = (payload.get("onix") or {}).get("DescriptiveDetail") or {}
    language = original = ""
    if not isinstance(dd, dict):
        return "", ""
    for item in _as_list(dd.get("Language")):
        role, code = "01", item
        if isinstance(item, dict):
            role = str(item.get("LanguageRole") or "01").strip() or "01"
            code = item.get("LanguageCode")
            if isinstance(code, dict):
                code = code.get("content")
        tag = language_tag(str(code or ""))
        if not tag:
            continue
        role = role.zfill(2) if role.isdigit() else role
        if role == "01" and not language:
            language = tag
        elif role == "02" and not original:
            original = tag
    return language, original


def _openbd_pages(payload: "dict[str, Any]") -> int:
    """Page count from ONIX ``Extent`` (``ExtentType`` 11 = main content, ``ExtentUnit`` 03 = pages), or 0."""
    dd = (payload.get("onix") or {}).get("DescriptiveDetail") or {}
    for ex in _as_list(dd.get("Extent") if isinstance(dd, dict) else None):
        if not isinstance(ex, dict):
            continue
        if str(ex.get("ExtentType") or "").strip() != "11" or str(ex.get("ExtentUnit") or "").strip() != "03":
            continue
        m = re.fullmatch(r"\s*(\d+)\s*", str(ex.get("ExtentValue") or ""))
        if m and int(m.group(1)) > 0:
            return int(m.group(1))
    return 0


def _openbd_edition(payload: "dict[str, Any]") -> str:
    dd = (payload.get("onix") or {}).get("DescriptiveDetail") or {}
    return str(dd.get("EditionStatement") or "").strip() if isinstance(dd, dict) else ""


def _openbd_title_reading(payload: "dict[str, Any]") -> str:
    td = ((payload.get("onix") or {}).get("DescriptiveDetail") or {}).get("TitleDetail") or {}
    for el in _as_list(td.get("TitleElement") if isinstance(td, dict) else None):
        text = (el or {}).get("TitleText") if isinstance(el, dict) else None
        if isinstance(text, dict) and text.get("collationkey"):
            return str(text["collationkey"]).strip()
    return ""


def _openbd_author_reading(payload: "dict[str, Any]") -> str:
    people = ((payload.get("onix") or {}).get("DescriptiveDetail") or {}).get("Contributor")
    keys = []
    for c in _as_list(people):
        pn = c.get("PersonName") if isinstance(c, dict) else None
        if isinstance(pn, dict) and pn.get("collationkey"):
            keys.append(str(pn["collationkey"]))
    return _clean_reading("; ".join(keys))


def _openbd_person_readings(payload: "dict[str, Any]") -> "list[tuple[str, str]]":
    """``(name, reading)`` for each ONIX ``Contributor`` that has a ``collationkey``."""
    people = ((payload.get("onix") or {}).get("DescriptiveDetail") or {}).get("Contributor")
    out: "list[tuple[str, str]]" = []
    for c in _as_list(people):
        if not isinstance(c, dict):
            continue
        pn = c.get("PersonName")
        name = pn.get("content") if isinstance(pn, dict) else pn
        key = pn.get("collationkey") if isinstance(pn, dict) else None
        reading = _clean_reading(str(key)) if key else ""
        if name and reading:
            out.append((str(name).strip(), reading))
    return out


def _clean_reading(text: str) -> str:
    """Readings in authority form lose their life dates like the names do."""
    return "; ".join(str(n) for n in parse_names(text))


# JPRO-ONIX ContributorRole codes openBD uses (ONIX code list 17).
_ONIX_ROLES = {
    "A01": "author", "A38": "author", "B01": "editor", "B06": "translator",
    "B20": "supervisor", "A12": "illustrator",
}


def _openbd_contributors(payload: "dict[str, Any]") -> "list[tuple[str, str]]":
    """``(name, role)`` from ONIX ``Contributor`` — only when roles are given
    (often they are empty; the exporters then read role words from ``author``)."""
    people = ((payload.get("onix") or {}).get("DescriptiveDetail") or {}).get("Contributor")
    out: "list[tuple[str, str]]" = []
    any_role = False
    for c in _as_list(people):
        if not isinstance(c, dict):
            continue
        name = (c.get("PersonName") or {}).get("content") if isinstance(c.get("PersonName"), dict) else c.get("PersonName")
        if not name:
            continue
        codes = [str(x) for x in _as_list(c.get("ContributorRole")) if x]
        any_role = any_role or bool(codes)
        role = next((_ONIX_ROLES[x] for x in codes if x in _ONIX_ROLES), "contributor" if codes else "author")
        out.append((str(name).strip(), role))
    return out if any_role else []


def _ndl(isbn: str, fetch: Fetch) -> Optional[Book]:
    """Look an ISBN up through NDL SRU (dcndl, onlyBib).

    OpenSearch usually omits the book's ``dcterms:language`` (its RSS
    ``<language>`` is the feed language, not the book). SRU includes it.
    Title search uses SRU too; see ``_ndl_search``. The ISBN the
    caller asked for is kept even when the record only lists an ISBN-10.
    """
    _body, books = _sru_search(f"isbn={isbn}", fetch, 15, limit=5)
    matched = [b for b in books if not b.isbn or b.isbn == isbn]
    chosen = next((b for b in matched if b.language), None) or (matched[0] if matched else None)
    if chosen is None:
        return None
    chosen.isbn = isbn
    return chosen

def _ndl_slash_name(name: str) -> str:
    """``尾田/栄一郎`` (family/given, used by some libraries) becomes ``尾田, 栄一郎``."""
    parts = name.split("/")
    if len(parts) == 2 and all(p.strip() for p in parts) and "," not in name:
        return f"{parts[0].strip()}, {parts[1].strip()}"
    return name


def _ndl_creators(item: str) -> str:
    """Every ``dc:creator`` of an NDL item, joined with ``"; "``.

    Some contributing libraries write the authority form as ``尾田/栄一郎``
    (family/given); that becomes ``尾田, 栄一郎`` so it is not read as two people.
    """
    out = []
    for m in re.finditer(r"<dc:creator[^>]*>([^<]+)</dc:creator>", item):
        name = _ndl_slash_name(html.unescape(m.group(1)).strip())
        if name:
            out.append(name)
    return "; ".join(out)


_NDL_ID_TYPES = {"JPNO": "jpno", "NDLBibID": "ndl_bibid", "NIIBibID": "ncid"}


def _ndl_ids(item: str) -> "dict[str, str]":
    """JP番号 / NDLBibID / NCID from an NDL item's typed ``dc:identifier``s."""
    out: "dict[str, str]" = {}
    for kind, value in re.findall(r'<dc:identifier[^>]*xsi:type="dcndl:(\w+)"[^>]*>([^<]+)</dc:identifier>', item):
        key = _NDL_ID_TYPES.get(kind)
        if key and key not in out:
            out[key] = html.unescape(value).strip()
    return out


def _ndl_author_reading(item: str) -> str:
    found = re.findall(r"<dcndl:creatorTranscription[^>]*>([^<]+)</dcndl:creatorTranscription>", item)
    return _clean_reading("; ".join(html.unescape(x).strip() for x in found))


def _ndl_contributors(item: str) -> "list[tuple[str, str]]":
    """Roles from the 責任表示 in an NDL item's description.

    The 責任表示 names people as printed (``J.K.ローリング 作,松岡佑子 訳``);
    when it lists as many people as there are ``dc:creator`` entries, the
    authority forms are kept and only the roles taken from it (both follow
    the title page order). Empty when there is no 責任表示.
    """
    m = re.search(r"責任表示：([^<]+)", item)
    if not m:
        return []
    stated = parse_contributors(html.unescape(m.group(1)).replace(",", "、"))
    creators = [n for c in _ndl_creators(item).split("; ") for n in parse_names(c)[:1]]
    if creators and len(creators) == len(stated):
        return [(str(n), c.role) for n, c in zip(creators, stated)]
    return [(str(c.name), c.role) for c in stated]


def _google(isbn: str, fetch: Fetch) -> Optional[Book]:
    st, body = fetch("https://www.googleapis.com/books/v1/volumes", {"q": "isbn:" + isbn}, 8)
    if st != 200:
        return None
    v = ((json.loads(body or "{}").get("items") or [{}])[0].get("volumeInfo")) or {}
    if not v.get("title"):
        return None
    sub = " ".join(str(v.get("subtitle") or "").split())
    title = v["title"]
    if sub and not title.rstrip().endswith(sub):
        title = title + "：" + sub
    subtitle = sub if sub and Book("", title, subtitle=sub).main_title != title else ""
    cover = _https(((v.get("imageLinks") or {}).get("thumbnail") or "")).replace("&edge=curl", "")
    return Book(
        isbn, title, "、".join(v.get("authors") or []), v.get("publisher", ""), (v.get("publishedDate") or "")[:4],
        cover, "Google Books", issued=issued_month(v.get("publishedDate") or ""),
        language=language_tag(str(v.get("language") or "")),
        pages=_positive_int(v.get("pageCount")), subtitle=subtitle,
    )


def _positive_int(value: Any) -> int:
    """A positive whole number from an int or a digit string, else 0 (``True`` is not one)."""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value if value > 0 else 0
    m = re.fullmatch(r"\s*(\d+)\s*", str(value or ""))
    return int(m.group(1)) if m else 0


def _openlibrary(isbn: str, fetch: Fetch) -> Optional[Book]:
    st, body = fetch("https://openlibrary.org/api/books", {"bibkeys": "ISBN:" + isbn, "format": "json", "jscmd": "data"}, 8)
    if st != 200:
        return None
    v = json.loads(body or "{}").get("ISBN:" + isbn)
    if not v or not v.get("title"):
        return None
    title = v["title"] + (": " + v["subtitle"] if v.get("subtitle") else "")
    published = str(v.get("publish_date") or "")
    extent, pages = _ol_pages(v)
    return Book(
        isbn, title, "、".join(a.get("name", "") for a in v.get("authors") or []),
        "、".join(p.get("name", "") for p in v.get("publishers") or []), _ol_year(published),
        (v.get("cover") or {}).get("medium", ""), "Open Library",
        issued=issued_month(published) if _OL_ISO_MONTH.match(published) else "",
        extent=extent, pages=pages, publisher_place=_ol_place(v.get("publish_places")),
    )


def _ol_pages(v: "dict[str, Any]") -> "tuple[str, int]":
    """``(extent, pages)`` from Open Library ``pagination`` / ``number_of_pages``.

    ``extent`` is ``pagination`` as written (``x, 190 p.``). ``pages`` is
    ``number_of_pages`` when it is a positive number, else the count of a plain
    ``190 p.`` pagination; ``x, 190 p.`` alone leaves it 0.
    """
    pagination = " ".join(str(v.get("pagination") or "").split())
    pages = _positive_int(v.get("number_of_pages"))
    if not pages:
        m = _PLAIN_PAGES.match(pagination)
        pages = int(m.group(1)) if m else 0
    return pagination, pages


def _ol_place(places: Any) -> str:
    """The first ``publish_places`` name (``{"name": "Sebastopol, Calif."}``), or ``""``."""
    for p in _as_list(places):
        name = p.get("name") if isinstance(p, dict) else p
        name = " ".join(str(name or "").split())
        if name:
            return name
    return ""


_OL_YEAR = re.compile(r"(?<!\d)(\d{4})(?!\d)")
_OL_ISO_MONTH = re.compile(r"\s*\d{4}-\d{1,2}(?:-\d{0,2})?\s*$")


def _ol_year(text: str) -> str:
    """The year in an Open Library ``publish_date`` (free text), or ``""``.

    The first run of exactly four digits: Open Library writes ``March 1990``,
    ``Apr 13, 2021``, ``1999 May 31`` and ``2015-03-03`` alike.

    >>> [_ol_year(x) for x in ("March 1990", "Apr 13, 2021", "1999 May 31", "2015-03-03", "2018-01-", "c1999", "")]
    ['1990', '2021', '1999', '2015', '2018', '1999', '']
    """
    m = _OL_YEAR.search(text or "")
    return m.group(1) if m else ""


def _first(v: Any) -> str:
    if isinstance(v, list):
        v = v[0] if v else ""
    if isinstance(v, dict):
        v = v.get("@value") or v.get("@id") or ""
    return str(v or "").strip()


def _cinii(isbn: str, fetch: Fetch) -> Optional[Book]:
    """CiNii Books (university library holdings). Optional: not in the default order.

    CiNii asks callers to register an application ID; set ``HONDANA_CINII_APPID``
    to send one. Enable with ``lookup(isbn, order=(..., "cinii"))``.
    """
    params: "dict[str, Any]" = {"isbn": isbn, "format": "json", "count": 1}
    appid = os.environ.get("HONDANA_CINII_APPID", "")
    if appid:
        params["appid"] = appid
    st, body = fetch("https://ci.nii.ac.jp/books/opensearch/search", params, 10)
    if st != 200:
        return None
    graph = json.loads(body or "{}").get("@graph") or [{}]
    items = (graph[0] or {}).get("items") or []
    if not items:
        return None
    it = items[0]
    title = _first(it.get("title"))
    if not title:
        return None
    year = (re.search(r"\d{4}", _first(it.get("dc:date"))) or [""])[0]
    return Book(
        isbn, title, _first(it.get("dc:creator")), _first(it.get("dc:publisher")), year, "", "CiNii Books",
        issued=issued_month(_first(it.get("dc:date"))),
        ncid=_cinii_ncid(it),
        language=language_tag(_first(it.get("dc:language"))),
    )


def _cinii_ncid(item: "dict[str, Any]") -> str:
    m = re.search(r"/ncid/([A-Z]{2}\d{7}[\dX])", _first(item.get("@id")) or _first(item.get("link")))
    return m.group(1) if m else ""


SOURCES: "dict[str, Source]" = {"openbd": _openbd, "ndl": _ndl, "google": _google, "openlibrary": _openlibrary, "cinii": _cinii}
DEFAULT_ORDER = ("openbd", "ndl", "google", "openlibrary")


class RateLimited(Exception):
    """NDL answered HTTP 429 (its limit on simultaneous requests).

    Passed to ``on_error("ndl", …)`` when a request is retried and again
    when the retry is refused too; it is never raised.
    """


#: Seconds to wait before the one retry of an NDL request that got HTTP 429.
#: NDL's 429 carries no ``Retry-After`` header (checked 2026-12-03) and
#: ``fetch`` only returns status and body, so the wait is fixed and short.
RETRY_WAIT = 3.0
_NDL_API = "https://ndlsearch.ndl.go.jp/"


def _sleep_for_retry(seconds: float) -> None:
    time.sleep(seconds)


def _polite(
    fetch: Fetch,
    retry: bool,
    on_error: Optional[Callable[[str, BaseException], None]],
) -> Fetch:
    """``fetch`` that retries an NDL request once after HTTP 429.

    Only NDL Search requests are retried, once each; every other source and
    status passes through untouched. ``on_error("ndl", RateLimited)`` says so
    before the wait and again if the retry is refused too.
    """
    if not retry:
        return fetch

    def wrapped(url: str, params: "dict[str, Any]", timeout: float) -> "tuple[int, str]":
        res = fetch(url, params, timeout)
        if res[0] != 429 or not url.startswith(_NDL_API):
            return res
        if on_error:
            on_error("ndl", RateLimited(f"NDL answered HTTP 429; retrying once after {RETRY_WAIT:g} s"))
        _sleep_for_retry(RETRY_WAIT)
        res = fetch(url, params, timeout)
        if res[0] == 429 and on_error:
            on_error("ndl", RateLimited("NDL still answers HTTP 429; giving up"))
        return res

    return wrapped


def _subtitle_opt(book: Optional[Book], split_subtitle: bool) -> Optional[Book]:
    """With ``split_subtitle=False`` drop ``Book.subtitle``; ``title`` is never changed."""
    if book is not None and not split_subtitle:
        book.subtitle = ""
    return book


def _with_timeout(fetch: Fetch, timeout: float) -> Fetch:
    return lambda url, params, _ignored: fetch(url, params, timeout)


def _recording(fetch: Fetch, sink: "list[str]") -> Fetch:
    def f(url: str, params: "dict[str, Any]", timeout: float) -> "tuple[int, str]":
        res = fetch(url, params, timeout)
        sink.append(res[1])
        return res

    return f


_MERGE_FIELDS = ("title", "author", "publisher", "year", "cover", "ccode", "ndc", "contributors", "title_reading", "author_reading",
                 "series", "volume", "edition", "issued", "jpno", "ndl_bibid", "ncid", "language",
                 "original_title", "original_language", "person_readings",
                 "extent", "pages", "size", "publisher_place", "subtitle",
                 "series_number", "series_reading",
                 "format", "description", "toc")


def _merge_books(books: "list[Book]") -> Book:
    """Build one Book by preferring the first non-empty value for each field.

    Sources that contributed at least one field are joined with ``+``
    (e.g. ``"openBD+NDL"``). ``raw`` keeps the first non-``None`` body.
    """
    out = Book(isbn=books[0].isbn)
    contributors: "list[str]" = []
    for b in books:
        used = False
        for f in _MERGE_FIELDS:
            if not getattr(out, f) and getattr(b, f):
                setattr(out, f, getattr(b, f))
                used = True
        if used and b.source and b.source not in contributors:
            contributors.append(b.source)
        if used and b.attribution and not out.attribution:
            # a field came from a source that asks for credit: keep its line
            out.licence, out.attribution = b.licence, b.attribution
        if out.raw is None and b.raw is not None:
            out.raw = b.raw
    out.source = "+".join(contributors)
    if out.subtitle and out.main_title == out.title:  # the merged title is not the one it was split from
        out.subtitle = ""
    if not out.series:
        out.series_number = out.series_reading = ""
    else:
        if out.series_number and not series_number_of(out.series):
            # the series came from a source that gives the name only: keep the number joined
            out.series = f"{out.series} ; {out.series_number}"
        elif not out.series_number:
            out.series_number = series_number_of(out.series)
    return out


def _fill_from_ndl(
    book: Book,
    isbn: str,
    fetch: Fetch,
    timeouts: Optional["dict[str, float]"],
    on_error: Optional[Callable[[str, BaseException], None]],
) -> Book:
    """Fill every missing field from the NDL response already requested.

    The first source keeps every field it already filled. A subtitle taken
    from NDL is kept only when it belongs to the title in use. On failure
    the book is unchanged.
    """
    f = fetch if not timeouts or "ndl" not in timeouts else _with_timeout(fetch, timeouts["ndl"])
    try:
        ndl = _ndl(isbn, f)
    except Exception as e:  # timeout, parse error: keep the first source
        if on_error:
            on_error("ndl", e)
        return book
    if not ndl:
        return book
    before = {name: getattr(book, name) for name in _MERGE_FIELDS}
    for name in _MERGE_FIELDS:
        if not getattr(book, name) and getattr(ndl, name):
            setattr(book, name, getattr(ndl, name))
    if not before["subtitle"] and book.subtitle and book.main_title == book.title:
        # NDL's subtitle does not belong to the title the first source gave
        book.subtitle = ""
    if not book.series:
        book.series_number = book.series_reading = ""
    else:
        if book.series_number and not series_number_of(book.series):
            book.series = f"{book.series} ; {book.series_number}"
        elif not book.series_number:
            book.series_number = series_number_of(book.series)
    used = any(getattr(book, name) != before[name] for name in _MERGE_FIELDS)
    if used and book.source and "NDL" not in book.source.split("+"):
        book.source = f"{book.source}+NDL"
    return book


def _wants_ndl(book: Book) -> bool:
    """Roles are missing, or the book is a translation and has no original title yet."""
    if not book.contributors:
        return True
    return not book.original_title and any(role == "translator" for _, role in book.contributors)


def lookup(
    raw_isbn: str,
    *,
    fetch: Fetch = urllib_fetch,
    order: Iterable[str] = DEFAULT_ORDER,
    on_error: Optional[Callable[[str, BaseException], None]] = None,
    timeouts: Optional["dict[str, float]"] = None,
    raw: bool = False,
    merge: bool = False,
    jpsearch_policy: Optional[Any] = None,
    on_skip: Optional[Callable[[str, str], None]] = None,
    retry: bool = True,
    split_subtitle: bool = True,
) -> Optional[Book]:
    """Look an ISBN up. Returns ``None`` for an invalid ISBN or when no source knows it.

    ``timeouts`` overrides the per-request timeout of some sources, in seconds
    (defaults: NDL 15, CiNii 10, the others 8), e.g. ``timeouts={"ndl": 30}``.

    ``raw=True`` keeps the winning source's response body on ``Book.raw``, for
    debugging a field that came out wrong. It is left out of ``to_dict()`` otherwise.
    With ``merge=True``, ``raw`` keeps the first successful source's body.

    ``merge=True`` queries every source in ``order`` and fills missing fields from
    later ones (first non-empty wins per field). Default ``False`` keeps the
    first-wins behaviour, except when the winning source has no roles, or
    its roles include a translator but it has no ``original_title``, and
    ``"ndl"`` is in ``order`` but has not been tried yet: NDL is asked once
    and every field the winning source left empty is filled from that
    response (roles, language, place, extent, identifiers, …). Fields the
    first source already filled are kept. A subtitle from NDL is kept only
    when it belongs to the title in use. If that request fails, the
    original record is kept.

    ``"jpsearch"`` (Japan Search) is opt-in: ``order=(..., "jpsearch")``.
    It matches the ISBN exactly through the SPARQL endpoint, applies each
    database's terms (``jpsearch_policy``, ``on_skip`` as in :func:`search`)
    and fills ``Book.licence`` / ``Book.attribution``; with ``merge=True``
    the credit line is kept when one of its fields was used.

    An NDL request answered with HTTP 429 (NDL limits simultaneous requests)
    is repeated once after :data:`RETRY_WAIT` seconds, and ``on_error`` gets a
    :class:`RateLimited` for it; ``retry=False`` turns that off.

    ``split_subtitle`` (default ``True``) keeps ``Book.subtitle`` when the source
    has one: NDL writes the title ``main : sub``, openBD's ONIX ``Subtitle`` is
    joined into ``title`` the same way, and Google Books joins with ``：``.
    ``split_subtitle=False`` leaves ``Book.subtitle`` empty,
    so the exporters write the whole title as one title. ``Book.title`` is the
    full title either way.
    """
    isbn = to_isbn13(raw_isbn, strict=True)
    if not isbn:
        return None
    fetch = _polite(fetch, retry, on_error)
    unknown = set(timeouts or ()) - set(SOURCES) - {"jpsearch"}
    if unknown:
        raise ValueError(f"unknown source(s) in timeouts: {', '.join(sorted(unknown))}")
    order = tuple(order)
    found: "list[Book]" = []
    tried_ndl = False
    for name in order:
        f = fetch if not timeouts or name not in timeouts else _with_timeout(fetch, timeouts[name])
        last: "list[str]" = []
        if raw:
            f = _recording(f, last)
        try:
            if name == "ndl":
                tried_ndl = True
            if name == "jpsearch":
                b = _jpsearch_lookup(isbn, f, jpsearch_policy, on_skip, raw)
            else:
                b = SOURCES[name](isbn, f)
        except Exception as e:  # network, JSON, anything: next source
            if on_error:
                on_error(name, e)
            continue
        if b:
            if raw and last and b.raw is None:
                b.raw = last[-1]
            if not merge:
                if _wants_ndl(b) and not tried_ndl and "ndl" in order:
                    b = _fill_from_ndl(b, isbn, fetch, timeouts, on_error)
                return _subtitle_opt(b, split_subtitle)
            found.append(b)
    if not found:
        return None
    return _subtitle_opt(_merge_books(found), split_subtitle) if merge else None



# --- lookup by library identifier (no ISBN) ---------------------------------

_JPNO_RE = re.compile(r"^(?:jpn?o[:\s]*)?(\d{7,10})$", re.I)
_NCID_RE = re.compile(r"\b([A-Z]{2}\d{7}[\dX])\b")
_NDL_BIB_RE = re.compile(r"(?:I|/bib/)?(\d{6,})$", re.I)
# NDL holdings records in NDL Search use this itemno prefix + NDLBibID.
_NDL_ITEMNO_PREFIX = "R100000002-I"


def _norm_jpno(value: str) -> str:
    m = _JPNO_RE.match((value or "").strip())
    return m.group(1) if m else ""


def _norm_ndl_bibid(value: str) -> str:
    text = (value or "").strip()
    m = re.search(r"I(\d{6,})\b", text, re.I)
    if m:
        return m.group(1)
    m = re.search(r"(?:/bib/)?(\d{6,})\s*$", text)
    return m.group(1) if m else ""


def _norm_ncid(value: str) -> str:
    m = _NCID_RE.search((value or "").strip().upper())
    return m.group(1) if m else ""


def _xml_blocks(xml: str, tag: str) -> list[str]:
    return re.findall(r"<%s(?:\s[^>]*)?>([\s\S]*?)</%s>" % (tag, tag), xml)


def _direct_text(block: str) -> str:
    text = html.unescape((block or "").strip())
    return text if text and "<" not in text else ""


def _xml_value(xml: str, tag: str) -> str:
    """Direct text of ``tag``, or the first ``rdf:value`` / ``foaf:name`` inside it."""
    for block in _xml_blocks(xml, tag):
        direct = _direct_text(block)
        if direct:
            return direct
        for inner in ("rdf:value", "foaf:name"):
            for child in _xml_blocks(block, inner):
                text = _direct_text(child)
                if text:
                    return text
    return ""


def _xml_nested(xml: str, tag: str, inner: str) -> list[str]:
    out: list[str] = []
    for block in _xml_blocks(xml, tag):
        for child in _xml_blocks(block, inner):
            text = _direct_text(child)
            if text:
                out.append(text)
    return out


def _sru_record_xml(body: str) -> list[str]:
    """``dcndl:BibResource`` fragments from an SRU searchRetrieve response."""
    out: list[str] = []
    for raw in re.findall(r"<recordData>([\s\S]*?)</recordData>", body or ""):
        rd = html.unescape(raw) if "&lt;" in raw[:80] else raw
        m = re.search(r"<dcndl:BibResource[\s\S]*?</dcndl:BibResource>", rd)
        out.append(m.group(0) if m else rd)
    return out


def _ndl_person_readings(xml: str) -> "list[tuple[str, str]]":
    """``(name, reading)`` for each ``dcterms:creator`` agent that has a transcription.

    The name is written as in ``contributors`` (authority form without life
    dates, ``Rowling, J. K``), so a reading can be looked up per person even
    when NDL reads only some of them (松岡佑子 has one, J.K. Rowling does not).
    """
    out: "list[tuple[str, str]]" = []
    for block in _xml_blocks(xml, "dcterms:creator"):
        names = [_ndl_slash_name(n) for n in (_direct_text(b) for b in _xml_blocks(block, "foaf:name")) if n]
        readings = [_direct_text(b) for b in _xml_blocks(block, "dcndl:transcription")]
        reading = _clean_reading(next((r for r in readings if r), ""))
        parsed = parse_names(names[0])[:1] if names else []
        if parsed and reading:
            out.append((str(parsed[0]), reading))
    return out


_ORIGINAL_TITLE = re.compile(r"^原(?:タイトル|書名)\s*[:：]\s*(.+)$", re.S)


def _ndl_original(xml: str) -> "tuple[str, str]":
    """``(original title, language)`` of a translation in a dcndl record.

    NDL writes the title as a note, ``<dcterms:description>原タイトル: Harry
    Potter and the philosopher's stone</dcterms:description>``, and the
    language in ``dcndl:originalLanguage`` (ISO 639-2). ``dcndl:alternative``
    is not used: it can be any other title form, not only the original. The
    language is kept only together with a title.
    """
    title = ""
    for block in _xml_blocks(xml, "dcterms:description"):
        m = _ORIGINAL_TITLE.match(_direct_text(block))
        if m and m.group(1).strip():
            title = " ".join(m.group(1).split())
            break
    if not title:
        return "", ""
    lang = ""
    for block in _xml_blocks(xml, "dcndl:originalLanguage"):
        lang = language_tag(_direct_text(block))
        if lang:
            break
    return title, lang


_ISBD_SEP = " : "


def _split_subtitle(title: str) -> str:
    """The subtitle of an NDL title written ``main : sub`` (ISBD), or ``""``.

    Only the first `` : `` with text on both sides splits; ``Re:ゼロ`` or a
    colon without spaces is not a separator.
    """
    head, sep, tail = (title or "").partition(_ISBD_SEP)
    return tail.strip() if sep and head.strip() and tail.strip() else ""


_PLAIN_PAGES = re.compile(r"^(\d+)\s*p\.?$")
_SIZE = re.compile(r"^\d+(?:\.\d+)?(?:\s*[x×]\s*\d+(?:\.\d+)?)?\s*cm\b")


def _ndl_extent(xml: str) -> "tuple[str, int, str]":
    """``(extent, pages, size)`` from ``dcterms:extent`` (``237p ; 21cm``).

    NDL OpenSearch names the same statement ``dc:extent``; it is read when
    there is no ``dcterms:extent``.
    """
    return _extent_parts(_xml_value(xml, "dcterms:extent") or _xml_value(xml, "dc:extent"))


def _extent_parts(raw: str) -> "tuple[str, int, str]":
    """``(extent, pages, size)`` from an extent statement (``237p ; 21cm``).

    ``pages`` only when the first part is a plain ``Np``; ``xii, 237p``,
    ``421p 図版`` and ``3冊`` keep the extent string and leave it 0.
    ``size`` is the ``21cm`` part when there is one. ``extent`` is kept as
    the source wrote it; pages and size are read after folding full-width
    digits and letters (NDL sometimes writes ``２２２ｐ ; １６ｃｍ``).
    """
    extent = " ".join((raw or "").split())
    if not extent:
        return "", 0, ""
    parts = [p.strip() for p in width(extent).split(";")]
    m = _PLAIN_PAGES.match(parts[0])
    pages = int(m.group(1)) if m else 0
    size = ""
    for part in parts[1:]:
        sm = _SIZE.match(part)
        if sm:
            size = " ".join(sm.group(0).split())
            break
    return extent, pages, size


_SERIES_SEP = " ; "


def series_number_of(series: str) -> str:
    """The number within the series: the part after the last ISBD `` ; ``, or ``""``.

    >>> series_number_of("岩波新書 新赤版 ; 1994"), series_number_of("岩波文庫")
    ('1994', '')
    """
    head, sep, tail = (series or "").strip().rpartition(_SERIES_SEP)
    return tail.strip() if sep and head.strip() and tail.strip() else ""


def _series_number_key(number: str) -> "tuple[tuple[int, int, str], ...]":
    """Natural order for series numbers: ``9`` before ``10``, ``む-5-9`` before ``む-5-29``."""
    text = width(number or "")
    return tuple((0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.findall(r"\d+|\D+", text) if t.strip())


def _without_series_number(text: str, number: str) -> str:
    text = (text or "").strip()
    if number and series_number_of(text) == number:
        return text.rpartition(_SERIES_SEP)[0].strip()
    return text


def _ndl_series_reading(xml: str) -> str:
    """The series reading: ``dcndl:transcription`` inside ``dcndl:seriesTitle`` (SRU),
    or ``dcndl:seriesTitleTranscription`` (OpenSearch)."""
    # Not _clean_reading: that splits on ";" as a list of people and would
    # drop the " ; 1994" number. The reading is kept as NDL writes it.
    for block in _xml_blocks(xml, "dcndl:seriesTitle"):
        for child in _xml_blocks(block, "dcndl:transcription"):
            reading = " ".join(_direct_text(child).split())
            if reading:
                return reading
    return " ".join(_xml_value(xml, "dcndl:seriesTitleTranscription").split())


def _ndl_publisher_place(xml: str) -> str:
    """``dcndl:location`` of the first publisher (``foaf:Agent``), or ``""``.

    The place of a later publisher is not used: co-published books keep the
    first publisher, as ``publisher`` lists them in order.
    """
    for block in _xml_blocks(xml, "dcterms:publisher"):
        if any(_direct_text(b) for b in _xml_blocks(block, "foaf:name")):
            return next((t for t in (_direct_text(b) for b in _xml_blocks(block, "dcndl:location")) if t), "")
    return ""


def _sru_ids(xml: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for attrs, value in re.findall(
        r"<dcterms:identifier([^>]*)>([^<]*)</dcterms:identifier>", xml
    ):
        value = html.unescape(value).strip()
        if not value:
            continue
        if "JPNO" in attrs and "jpno" not in out:
            out["jpno"] = value
        elif "NDLBibID" in attrs and "ndl_bibid" not in out:
            out["ndl_bibid"] = value
        elif "NIIBibID" in attrs and "ncid" not in out:
            out["ncid"] = value
        elif "ISBN" in attrs and "isbn" not in out:
            isbn = to_isbn13(value, strict=True)
            if isbn:
                out["isbn"] = isbn
    return out


def _book_from_dcndl(xml: str) -> Optional[Book]:
    """Build a Book from one NDL SRU ``dcndl:BibResource``."""
    title = _xml_value(xml, "dcterms:title") or _xml_value(xml, "dc:title")
    if not title:
        return None
    names = [_ndl_slash_name(n) for n in _xml_nested(xml, "dcterms:creator", "foaf:name")]
    # SRU sends one dc:creator per 責任表示 (「J.K.ローリング 作」「松岡佑子 訳」);
    # join them all, or translators and editors after the first are lost.
    statement = "、".join(t for t in (_direct_text(b) for b in _xml_blocks(xml, "dc:creator")) if t)
    author = "; ".join(names) if names else statement
    pubs = _xml_nested(xml, "dcterms:publisher", "foaf:name")
    publisher = "、".join(pubs) if pubs else _xml_value(xml, "dcterms:publisher")
    issued_raw = _xml_value(xml, "dcterms:date") or _xml_value(xml, "dcterms:issued")
    year = (re.search(r"\d{4}", issued_raw) or [""])[0] if issued_raw else ""
    title_reading = ""
    for block in _xml_blocks(xml, "dc:title"):
        for child in _xml_blocks(block, "dcndl:transcription"):
            title_reading = _clean_reading(_direct_text(child))
            if title_reading:
                break
        if title_reading:
            break
    author_reading = _clean_reading("; ".join(_xml_nested(xml, "dcterms:creator", "dcndl:transcription")))
    # 責任表示 in dc:creator, authority names kept when the counts match.
    contributors: list[tuple[str, str]] = []
    if statement:
        stated = parse_contributors(statement.replace(",", "、"))
        creators = [n for c in author.split("; ") for n in parse_names(c)[:1]]
        if creators and len(creators) == len(stated):
            contributors = [(str(n), c.role) for n, c in zip(creators, stated)]
        elif stated:
            contributors = [(str(c.name), c.role) for c in stated]
    ids = _sru_ids(xml)
    original_title, original_language = _ndl_original(xml)
    person_readings = _ndl_person_readings(xml)
    extent, pages, size = _ndl_extent(xml)
    return Book(
        ids.get("isbn", ""),
        title,
        author,
        publisher,
        year,
        "",
        "NDL",
        contributors=contributors,
        title_reading=title_reading,
        author_reading=author_reading,
        person_readings=person_readings,
        series=_xml_value(xml, "dcndl:seriesTitle"),
        series_number=series_number_of(_xml_value(xml, "dcndl:seriesTitle")),
        series_reading=_ndl_series_reading(xml),
        volume=_xml_value(xml, "dcndl:volume"),
        edition=_xml_value(xml, "dcndl:edition"),
        issued=issued_month(issued_raw),
        language=_ndl_language(xml),
        original_title=original_title,
        original_language=original_language,
        jpno=ids.get("jpno", ""),
        ndl_bibid=ids.get("ndl_bibid", ""),
        ncid=ids.get("ncid", ""),
        extent=extent,
        pages=pages,
        size=size,
        publisher_place=_ndl_publisher_place(xml),
        subtitle=_split_subtitle(title),
    )


def _sru_search(query: str, fetch: Fetch, timeout: float = 15, limit: int = 1) -> tuple[Optional[str], list[Book]]:
    params: dict[str, Any] = {
        "operation": "searchRetrieve",
        "version": "1.2",
        "recordSchema": "dcndl",
        "recordPacking": "xml",
        "onlyBib": "true",
        "maximumRecords": max(1, min(int(limit), 10)),
        "query": query,
    }
    st, body = fetch("https://ndlsearch.ndl.go.jp/api/sru", params, timeout)
    if st != 200 or not body:
        return (body if st == 200 else None), []
    books = []
    for rec in _sru_record_xml(body):
        b = _book_from_dcndl(rec)
        if b:
            books.append(b)
        if len(books) >= limit:
            break
    return body, books


def _cinii_ncid_book(item: dict[str, Any]) -> Optional[Book]:
    """Book from a CiNii Books NCID JSON-LD record (``/ncid/….json`` or OpenSearch item)."""
    def values(v: Any, lang: Optional[str] = None) -> list[str]:
        out: list[str] = []
        for x in _as_list(v):
            if isinstance(x, dict):
                if lang is not None and str(x.get("@language") or "") != lang:
                    continue
                if lang is None and x.get("@language"):
                    continue
                text = str(x.get("@value") or x.get("dc:title") or x.get("@id") or "").strip()
            else:
                if lang is not None:
                    continue
                text = str(x or "").strip()
            if text:
                out.append(text)
        return out

    title = (values(item.get("dc:title") or item.get("title")) or [""])[0]
    if not title:
        return None
    # ja-hrkt reading sitting beside the title in dc:title
    readings = values(item.get("dc:title"), lang="ja-hrkt")
    isbn = ""
    for part in _as_list(item.get("dcterms:hasPart")):
        ident = _first(part.get("@id") if isinstance(part, dict) else part)
        m = re.search(r"isbn[:-]?(\d[\d\- ]{8,})", ident, re.I)
        if m:
            isbn = to_isbn13(m.group(1), strict=True) or ""
            if isbn:
                break
    series = ""
    for part in _as_list(item.get("dcterms:isPartOf")):
        raw = ""
        if isinstance(part, dict):
            raw = _first(part.get("dc:title"))
        if raw:
            series = raw.split(",")[0].strip() or raw
            break
    date = _first(item.get("prism:publicationDate")) or _first(item.get("dc:date"))
    ncid = _first(item.get("cinii:ncid")) or _cinii_ncid(item)
    return Book(
        isbn,
        title,
        _first(item.get("dc:creator")),
        "、".join(values(item.get("dc:publisher"))) or _first(item.get("dc:publisher")),
        (re.search(r"\d{4}", date) or [""])[0] if date else "",
        "",
        "CiNii Books",
        title_reading=_clean_reading("; ".join(readings)),
        series=series,
        edition=_first(item.get("prism:edition")),
        issued=issued_month(date),
        language=language_tag(_first(item.get("dc:language"))),
        ncid=ncid,
        contributors=[(str(c.name), c.role) for c in parse_contributors(_first(item.get("dc:creator")))],
    )


def _cinii_by_ncid(ncid: str, fetch: Fetch, timeout: float = 10) -> tuple[Optional[str], Optional[Book]]:
    params: dict[str, Any] = {}
    appid = os.environ.get("HONDANA_CINII_APPID", "")
    if appid:
        params["appid"] = appid
    # The record URL is the richest form; OpenSearch is the fallback
    # (same appid convention as the ISBN source).
    st, body = fetch("https://ci.nii.ac.jp/ncid/%s.json" % ncid, params, timeout)
    if st == 200 and body:
        data = json.loads(body or "{}")
        nodes = data.get("@graph") or [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            # skip the wrapper that only points at the entity
            if not (node.get("dc:title") or node.get("title")):
                continue
            b = _cinii_ncid_book(node)
            if b:
                return body, b
    st, body = fetch(
        "https://ci.nii.ac.jp/books/opensearch/search",
        {**params, "ncid": ncid, "format": "json", "count": 1},
        timeout,
    )
    if st != 200 or not body:
        return body if st == 200 else None, None
    items = ((json.loads(body or "{}").get("@graph") or [{}])[0].get("items") or [])
    if not items:
        return body, None
    return body, _cinii_ncid_book(items[0])


def lookup_id(
    *,
    jpno: str = "",
    ndl_bibid: str = "",
    ncid: str = "",
    fetch: Fetch = urllib_fetch,
    on_error: Optional[Callable[[str, BaseException], None]] = None,
    timeouts: Optional["dict[str, float]"] = None,
    raw: bool = False,
    retry: bool = True,
    split_subtitle: bool = True,
) -> Optional[Book]:
    """Look a book up by JP番号, NDLBibID or NCID (exactly one of them).

    Pre-1981 Japanese books often have no ISBN; NDL SRU answers
    ``jpno="90035836"`` and ``itemno="R100000002-I…"`` (an NDLBibID),
    and CiNii Books answers an NCID. The result is the same ``Book`` as
    :func:`lookup`, with identifiers and, when the source sends them, an
    ISBN, language, series and readings filled in.

    ``timeouts`` may override ``"ndl"`` (default 15) or ``"cinii"`` (10).
    ``raw=True`` keeps the source body on ``Book.raw``. A missing or
    unknown identifier returns ``None``. CiNii's application-ID request
    is the same as the ISBN source: set ``HONDANA_CINII_APPID`` to send one.
    An NDL request answered with HTTP 429 is repeated once (``retry=False``
    turns that off), as in :func:`lookup`.

    ``split_subtitle`` (default ``True``) keeps ``Book.subtitle`` when NDL
    writes the title ``main : sub``; ``split_subtitle=False`` leaves it empty,
    so the exporters write the whole title as one title. ``Book.title`` is the
    full title either way.
    """
    kind, value = "", ""
    if jpno or ndl_bibid or ncid:
        present = [(k, v) for k, v in (("jpno", jpno), ("ndl_bibid", ndl_bibid), ("ncid", ncid)) if (v or "").strip()]
        if len(present) != 1:
            raise ValueError("lookup_id needs exactly one of jpno, ndl_bibid, ncid")
        kind, value = present[0]
    else:
        raise ValueError("lookup_id needs exactly one of jpno, ndl_bibid, ncid")

    fetch = _polite(fetch, retry, on_error)
    if kind == "jpno":
        ident = _norm_jpno(value)
        if not ident:
            return None
        ndl_timeout = (timeouts or {}).get("ndl", 15)
        try:
            body, books = _sru_search(f"jpno={ident}", fetch, ndl_timeout)
        except Exception as e:
            if on_error:
                on_error("ndl", e)
            return None
        b = books[0] if books else None
        if b and raw and body is not None:
            b.raw = body
        return _subtitle_opt(b, split_subtitle)

    if kind == "ndl_bibid":
        ident = _norm_ndl_bibid(value)
        if not ident:
            return None
        ndl_timeout = (timeouts or {}).get("ndl", 15)
        queries = [f"itemno={_NDL_ITEMNO_PREFIX}{ident}"]
        # A bare anywhere search is the fallback when the record is not
        # in the NDL holdings prefix; we then keep only an exact NDLBibID match.
        try:
            body, books = _sru_search(queries[0], fetch, ndl_timeout, limit=1)
            if not books:
                body, books = _sru_search(f"anywhere={ident}", fetch, ndl_timeout, limit=10)
                books = [x for x in books if x.ndl_bibid == ident]
        except Exception as e:
            if on_error:
                on_error("ndl", e)
            return None
        b = books[0] if books else None
        if b and raw and body is not None:
            b.raw = body
        return _subtitle_opt(b, split_subtitle)

    ident = _norm_ncid(value)
    if not ident:
        return None
    cinii_timeout = (timeouts or {}).get("cinii", 10)
    try:
        body, b = _cinii_by_ncid(ident, fetch, cinii_timeout)
    except Exception as e:
        if on_error:
            on_error("cinii", e)
        return None
    if b and raw and body is not None:
        b.raw = body
    return _subtitle_opt(b, split_subtitle)


def lookup_many(
    isbns: Iterable[str],
    *,
    fetch: Fetch = urllib_fetch,
    order: Iterable[str] = DEFAULT_ORDER,
    on_error: Optional[Callable[[str, BaseException], None]] = None,
    timeouts: Optional["dict[str, float]"] = None,
    raw: bool = False,
    merge: bool = False,
    rate: float = 0.0,
    sleep: Callable[[float], None] = time.sleep,
    jpsearch_policy: Optional[Any] = None,
    on_skip: Optional[Callable[[str, str], None]] = None,
    retry: bool = True,
    split_subtitle: bool = True,
) -> "list[Optional[Book]]":
    """Look up many ISBNs; one ``Book|None`` per input, preserving order.

    ``rate`` is the minimum seconds between successive lookups (``0`` = no delay).
    ``sleep`` is injectable for tests. All other kwargs are forwarded to ``lookup``
    (including ``retry``: an NDL HTTP 429 is repeated once, on top of ``rate``).
    """
    order_t = tuple(order)
    out: "list[Optional[Book]]" = []
    for i, raw_isbn in enumerate(isbns):
        if i and rate > 0:
            sleep(rate)
        out.append(
            lookup(
                raw_isbn,
                fetch=fetch,
                order=order_t,
                on_error=on_error,
                timeouts=timeouts,
                raw=raw,
                merge=merge,
                jpsearch_policy=jpsearch_policy,
                on_skip=on_skip,
                retry=retry,
                split_subtitle=split_subtitle,
            )
        )
    return out


def _xml_tag(item: str, tag: str) -> str:
    m = re.search(r"<%s[^>]*>([^<]+)</%s>" % (tag, tag), item)
    return html.unescape(m.group(1)).strip() if m else ""


def _ndl_isbn(item: str) -> str:
    found: list[str] = []
    for m in re.finditer(r"<dc:identifier[^>]*>([^<]+)</dc:identifier>", item, re.I):
        found.append(html.unescape(m.group(1)))
    for raw in found:
        # "ISBN 978-4-00-310101-8" or a bare number
        for token in re.findall(r"97[89][\d\- ]{10,16}|\b\d{9}[\dXx]\b", raw):
            isbn = to_isbn13(token, strict=True)
            if isbn:
                return isbn
    return ""


def _book_from_ndl_item(item: str) -> Optional[Book]:
    title = _xml_tag(item, "title")
    if not title:
        return None
    issued = _xml_tag(item, "dcterms:issued")
    year = (re.search(r"\d{4}", issued) or [""])[0] if issued else ""
    ids = _ndl_ids(item)
    # OpenSearch sends the extent as dc:extent; size only when it is written
    # there. dcndl:publicationPlace is a country code (JP), so no place.
    extent, pages, size = _ndl_extent(item)
    series = _xml_tag(item, "dcndl:seriesTitle")
    return Book(
        _ndl_isbn(item),
        title,
        _ndl_creators(item),
        _xml_tag(item, "dc:publisher"),
        year,
        "",
        "NDL",
        contributors=_ndl_contributors(item),
        title_reading=_xml_tag(item, "dcndl:titleTranscription"),
        author_reading=_ndl_author_reading(item),
        series=series,
        series_number=series_number_of(series),
        series_reading=_ndl_series_reading(item),
        volume=_xml_tag(item, "dcndl:volume"),
        extent=extent,
        pages=pages,
        size=size,
        edition=_xml_tag(item, "dcndl:edition"),
        issued=issued_month(issued),
        language=_ndl_language(item),
        jpno=ids.get("jpno", ""),
        ndl_bibid=ids.get("ndl_bibid", ""),
        ncid=ids.get("ncid", ""),
        subtitle=_split_subtitle(title),
    )


def _cql_quote(value: str) -> str:
    """A CQL term: double-quoted, so ``AND`` / ``OR`` inside a title is not an operator."""
    return '"' + " ".join(value.split()).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ndl_sru_query(query: str, title: str, author: str) -> str:
    """CQL for NDL SRU: ``anywhere`` for free text, else ``title`` AND ``creator``."""
    if query:
        return "anywhere=" + _cql_quote(query)
    parts = []
    if title:
        parts.append("title=" + _cql_quote(title))
    if author:
        parts.append("creator=" + _cql_quote(author))
    return " AND ".join(parts)


#: Records asked from SRU per search. SRU has no relevance order (the default
#: is by title, and an exact title can sit hundreds of hits down), so a window
#: bigger than ``limit`` is fetched and ranked here with :func:`fold`.
_SRU_WINDOW_MIN, _SRU_WINDOW_MAX = 50, 100


def _ndl_search_sru(query: str, title: str, author: str, fetch: Fetch, limit: int) -> list[Book]:
    window = max(_SRU_WINDOW_MIN, min(int(limit) * 5, _SRU_WINDOW_MAX))
    params: dict[str, Any] = {
        "operation": "searchRetrieve",
        "version": "1.2",
        "recordSchema": "dcndl",
        "recordPacking": "xml",
        "onlyBib": "true",
        "maximumRecords": window,
        "query": _ndl_sru_query(query, title, author),
    }
    st, body = fetch("https://ndlsearch.ndl.go.jp/api/sru", params, 15)
    if st != 200 or not body:
        raise _SruUnavailable(st)
    out: list[Book] = []
    for rec in _sru_record_xml(body):
        b = _book_from_dcndl(rec)
        if b:
            out.append(b)
    out.sort(key=lambda b: _search_rank(b, query, title, author))
    return out[: max(1, int(limit))]


class _SruUnavailable(Exception):
    """SRU answered with an error status (429, 5xx …)."""


def _ndl_search(query: str, title: str, author: str, fetch: Fetch, limit: int) -> list[Book]:
    """NDL title / author search: SRU, and OpenSearch only when SRU fails.

    SRU returns the same dcndl record as the ISBN lookup (language, every
    責任表示, readings per person, original title). If it times out or
    answers with an error status, OpenSearch is asked instead so a search
    still works; if that fails too, its error is raised.
    """
    try:
        return _ndl_search_sru(query, title, author, fetch, limit)
    except Exception:
        return _ndl_search_opensearch(query, title, author, fetch, limit)


def _ndl_search_opensearch(query: str, title: str, author: str, fetch: Fetch, limit: int) -> list[Book]:
    params: dict[str, Any] = {"cnt": max(1, min(int(limit), 50))}
    if query:
        params["any"] = query
    else:
        if title:
            params["title"] = title
        if author:
            params["creator"] = author
    st, body = fetch("https://ndlsearch.ndl.go.jp/api/opensearch", params, 15)
    if st != 200 or "<item>" not in (body or ""):
        return []
    out: list[Book] = []
    for chunk in body.split("<item>")[1:]:
        b = _book_from_ndl_item(chunk)
        if b:
            out.append(b)
        if len(out) >= limit:
            break
    return out


def _ol_search(query: str, title: str, author: str, fetch: Fetch, limit: int) -> list[Book]:
    params: dict[str, Any] = {"limit": max(1, min(int(limit), 50))}
    if query:
        params["q"] = query
    else:
        if title:
            params["title"] = title
        if author:
            params["author"] = author
    st, body = fetch("https://openlibrary.org/search.json", params, 8)
    if st != 200:
        return []
    docs = json.loads(body or "{}").get("docs") or []
    out: list[Book] = []
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        name = str(doc.get("title") or "")
        subtitle = str(doc.get("subtitle") or "")
        if subtitle:
            name = name + (": " if name else "") + subtitle
        if not name:
            continue
        isbn = ""
        for raw in doc.get("isbn") or []:
            isbn = to_isbn13(str(raw), strict=True)
            if isbn:
                break
        cover = ""
        if doc.get("cover_i"):
            cover = "https://covers.openlibrary.org/b/id/%s-M.jpg" % doc["cover_i"]
        year = str(doc.get("first_publish_year") or "")
        year = year[:4] if year else ""
        authors = "、".join(str(a) for a in (doc.get("author_name") or []) if a)
        pubs = doc.get("publisher") or []
        publisher = str(pubs[0]) if pubs else ""
        out.append(Book(isbn, name, authors, publisher, year, cover, "Open Library"))
        if len(out) >= limit:
            break
    return out


def _jpsearch_lookup(
    isbn: str, fetch: Fetch, policy: Any, on_skip: Optional[Callable[[str, str], None]], raw: bool = False
) -> Optional[Book]:
    """``lookup()`` source for Japan Search: the first record that passes the policy."""
    from .jpsearch import JapanSearch, Policy

    client = JapanSearch(fetch, policy if policy is not None else Policy(), on_skip=on_skip)
    recs = client.lookup(isbn, limit=1, raw=raw)
    if not recs:
        return None
    b = recs[0].to_book()
    if raw and recs[0].raw is not None:
        b.raw = json.dumps(recs[0].raw, ensure_ascii=False)
    return b


def _jpsearch_source(policy: Any, on_skip: Optional[Callable[[str, str], None]], raw: bool) -> Any:
    """``search()`` source for Japan Search (imported lazily: optional)."""
    from .jpsearch import JapanSearch, Policy

    def run(query: str, title: str, author: str, fetch: Fetch, limit: int) -> "list[Book]":
        client = JapanSearch(fetch, policy if policy is not None else Policy(), on_skip=on_skip)
        out = []
        for rec in client.search(query, title=title, author=author, limit=limit, raw=raw):
            b = rec.to_book()
            if raw and rec.raw is not None:
                b.raw = json.dumps(rec.raw, ensure_ascii=False)
            out.append(b)
        return out

    return run


_SEARCH_SOURCES: dict[str, Any] = {"ndl": _ndl_search, "openlibrary": _ol_search}
DEFAULT_SEARCH_SOURCES = ("ndl", "openlibrary")


def _search_rank(book: Book, query: str, title: str, author: str) -> tuple[int, int, str]:
    q = fold(query or title)
    want_author = fold(author)
    ft = fold(book.title)
    fa = fold(book.author)
    # Main title before the ISBD " : " (NDL writes "main : sub"), whether or
    # not Book.subtitle is kept: an exact main title is not a partial match.
    fm = fold(book.title.partition(_ISBD_SEP)[0]) if _split_subtitle(book.title) else ft
    if q and ft == q:
        tscore = 0
    elif q and fm == q:
        tscore = 1
    elif q and ft.startswith(q):
        tscore = 2
    elif q and q in ft:
        tscore = 3
    elif q:
        tscore = 4
    else:
        tscore = 2
    if want_author:
        ascore = 0 if (want_author == fa or want_author in fa or (fa and fa in want_author)) else 1
    else:
        ascore = 0
    return (tscore, ascore, book.title)


def _search_merge_key(book: Book) -> tuple[str, ...]:
    if book.isbn:
        return ("isbn", book.isbn)
    title, author = fold(book.title), fold(book.author)
    if title or author:
        return ("text", title, author)
    return ("empty", book.source, book.title)


def search(
    query: str = "",
    *,
    title: str = "",
    author: str = "",
    fetch: Fetch = urllib_fetch,
    sources: Iterable[str] = DEFAULT_SEARCH_SOURCES,
    limit: int = 10,
    timeouts: Optional["dict[str, float]"] = None,
    on_error: Optional[Callable[[str, BaseException], None]] = None,
    raw: bool = False,
    jpsearch_policy: Optional[Any] = None,
    on_skip: Optional[Callable[[str, str], None]] = None,
    retry: bool = True,
    split_subtitle: bool = True,
) -> "list[Book]":
    """Search by title or author, without an ISBN.

    Queries NDL Search and Open Library (override with ``sources``), then
    ranks hits with :func:`hondana.fold` so typographic variants of the
    same title float to the top. Pass at least one of ``query``, ``title``
    or ``author``. ``limit`` caps the result list (per source, then again
    after merging). ``fetch``, ``timeouts``, ``on_error`` and ``raw``
    behave as in :func:`lookup`.

    ``"jpsearch"`` (Japan Search) is an opt-in source:
    ``sources=("ndl", "openlibrary", "jpsearch")``. Each database's terms
    are applied first (see :mod:`hondana.jpsearch`; ``jpsearch_policy`` is a
    :class:`hondana.jpsearch.Policy`, default ``Policy()``), and its books
    carry ``licence`` and ``attribution`` — the exporters write both into
    the record (see :mod:`hondana.export`); show the credit line wherever
    you show the record in another form. ``on_skip(database_id, reason)`` reports the Japan
    Search databases left out. A book found by an earlier source (same
    ISBN or same folded title + author) is kept from that source.

    An NDL request answered with HTTP 429 is repeated once after
    :data:`RETRY_WAIT` seconds (``retry=False`` turns that off), as in
    :func:`lookup`.

    Hits whose whole title, or whose main title before NDL's `` : ``
    subtitle, equals the query after :func:`fold` are ranked first.

    ``split_subtitle`` (default ``True``) keeps ``Book.subtitle`` when NDL
    writes the title ``main : sub``; ``split_subtitle=False`` leaves it empty,
    so the exporters write the whole title as one title. ``Book.title`` is the
    full title either way.
    """
    fetch = _polite(fetch, retry, on_error)
    query, title, author = (query or "").strip(), (title or "").strip(), (author or "").strip()
    if not (query or title or author):
        raise ValueError("search needs a query, title or author")
    sources = tuple(sources)
    unknown = set(timeouts or ()) - set(_SEARCH_SOURCES) - {"jpsearch"}
    if unknown:
        raise ValueError(f"unknown source(s) in timeouts: {', '.join(sorted(unknown))}")
    found: list[Book] = []
    seen: set[tuple[str, ...]] = set()
    for name in sources:
        if name not in _SEARCH_SOURCES and name != "jpsearch":
            raise ValueError(f"unknown search source: {name}")
    for name in sources:
        fn = _SEARCH_SOURCES.get(name) or _jpsearch_source(jpsearch_policy, on_skip, raw)
        f = fetch if not timeouts or name not in timeouts else _with_timeout(fetch, timeouts[name])
        last: list[str] = []
        if raw:
            f = _recording(f, last)
        try:
            hits = fn(query, title, author, f, limit)
        except Exception as e:  # network, JSON, anything: next source
            if on_error:
                on_error(name, e)
            continue
        for i, b in enumerate(hits):
            if raw and last and i == 0 and b.raw is None:
                b.raw = last[-1]
            key = _search_merge_key(b)
            if key in seen:
                continue
            seen.add(key)
            found.append(b)
    found.sort(key=lambda b: _search_rank(b, query, title, author))
    found = found[: max(1, int(limit))]
    for b in found:
        _subtitle_opt(b, split_subtitle)
    return found
