"""Batch 10: series number, series reading, pages from the NDL OpenSearch fallback."""
import json
import pathlib

import pytest

from hondana import Book, dumps, loads, lookup, search, to_bibtex, to_csl, to_ris
from hondana.lookup import series_number_of

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
# NDL OpenSearch response for ISBN 9784004319948, saved on 2026-12-14.
OPENSEARCH = (FIXTURES / "ndl_opensearch_9784004319948.xml").read_text(encoding="utf-8")

# SRU dcndl record of the same book. SRU answered HTTP 429 when this was
# written, so the record is written after the DC-NDL (RDF) format spec: the
# series reading sits in dcndl:transcription inside dcndl:seriesTitle.
SRU_BIB = """<dcndl:BibResource>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">978-4-00-431994-8</dcterms:identifier>
  <dcterms:title>社会学の新地平 : ウェーバーからルーマンへ</dcterms:title>
  <dc:title>
    <rdf:Description>
      <rdf:value>社会学の新地平 : ウェーバーからルーマンへ</rdf:value>
      <dcndl:transcription>シャカイガク ノ シンチヘイ : ウェーバー カラ ルーマン エ</dcndl:transcription>
    </rdf:Description>
  </dc:title>
  <dcndl:seriesTitle>
    <rdf:Description>
      <rdf:value>岩波新書 新赤版 ; 1994</rdf:value>
      <dcndl:transcription>イワナミ シンショ シンアカバン ; 1994</dcndl:transcription>
    </rdf:Description>
  </dcndl:seriesTitle>
  <dcterms:publisher>
    <foaf:Agent>
      <foaf:name>岩波書店</foaf:name>
      <dcndl:location>東京</dcndl:location>
    </foaf:Agent>
  </dcterms:publisher>
  <dcterms:extent>283p ; 18cm</dcterms:extent>
</dcndl:BibResource>"""
SRU = (200, "<searchRetrieveResponse><records><record><recordData>%s</recordData></record></records></searchRetrieveResponse>" % SRU_BIB)


def _search_fetch(sru, calls=None):
    def fetch(url, params, timeout):
        if calls is not None:
            calls.append(url)
        if "/api/sru" in url:
            return sru
        if "/api/opensearch" in url:
            return (200, OPENSEARCH)
        return (404, "")
    return fetch


def _lookup_fetch(host, resp):
    return lambda url, params, timeout: resp if host in url else (404, "")


# --- series number -----------------------------------------------------------

@pytest.mark.parametrize("series, number", [
    ("岩波新書 新赤版 ; 1994", "1994"),
    ("新潮文庫 ; む-5-29", "む-5-29"),
    ("文春文庫 ; な31-3", "な31-3"),
    ("岩波文庫", ""),
    ("", ""),
    ("A ; B ; 3", "3"),
    ("末尾 ;", ""),
])
def test_series_number_of(series, number):
    assert series_number_of(series) == number


def _openbd(summary):
    body = json.dumps([{"summary": dict({"title": "某書"}, **summary)}])
    return lookup("9784004319948", fetch=_lookup_fetch("openbd", (200, body)), order=("openbd",))


@pytest.mark.parametrize("summary, want", [
    ({"series": "岩波新書 新赤版", "volume": "1994"}, ("岩波新書 新赤版 ; 1994", "1994", "")),
    ({"series": "新潮文庫", "volume": "む-5-29"}, ("新潮文庫 ; む-5-29", "む-5-29", "")),
    ({"series": "ちくま新書", "volume": "１８１８"}, ("ちくま新書 ; １８１８", "１８１８", "")),
    ({"series": "岩波新書 ; 1994", "volume": "1994"}, ("岩波新書 ; 1994", "1994", "")),
    ({"series": "岩波文庫", "volume": ""}, ("岩波文庫", "", "")),
    ({"series": "", "volume": "3"}, ("", "", "3")),
])
def test_openbd_series_number(summary, want):
    b = _openbd(summary)
    assert (b.series, b.series_number, b.volume) == want
    assert b.series_reading == ""  # openBD sends no series reading


def test_ndl_sru_series_number_and_reading():
    b = lookup("9784004319948", fetch=_lookup_fetch("/api/sru", SRU), order=("ndl",))
    assert b.series == "岩波新書 新赤版 ; 1994"
    assert b.series_number == "1994"
    assert b.series_reading == "イワナミ シンショ シンアカバン ; 1994"


def test_ndl_sru_series_without_number():
    bib = SRU_BIB.replace("岩波新書 新赤版 ; 1994", "岩波文庫").replace(
        "イワナミ シンショ シンアカバン ; 1994", "イワナミ ブンコ")
    sru = (200, "<searchRetrieveResponse><records><record><recordData>%s</recordData></record></records></searchRetrieveResponse>" % bib)
    b = lookup("9784004319948", fetch=_lookup_fetch("/api/sru", sru), order=("ndl",))
    assert (b.series, b.series_number, b.series_reading) == ("岩波文庫", "", "イワナミ ブンコ")


def test_json_output_has_the_new_fields_only_when_set():
    b = lookup("9784004319948", fetch=_lookup_fetch("/api/sru", SRU), order=("ndl",))
    d = b.to_dict()
    assert d["series_number"] == "1994" and d["series_reading"] == "イワナミ シンショ シンアカバン ; 1994"
    plain = Book("", "x").to_dict()
    assert "series_number" not in plain and "series_reading" not in plain


SERIES = Book(isbn="9784004319948", title="社会学の新地平", series="岩波新書 新赤版 ; 1994", series_number="1994")


def test_exports():
    bib = to_bibtex(SERIES)
    assert "series = {岩波新書 新赤版 ; 1994}" in bib and "number = {1994}" in bib
    item = to_csl(SERIES)
    assert item["collection-title"] == "岩波新書 新赤版 ; 1994" and item["collection-number"] == "1994"
    ris = to_ris(SERIES).splitlines()
    assert "T2  - 岩波新書 新赤版 ; 1994" in ris
    assert not any(line.startswith("VL") for line in ris)
    plain = to_bibtex(Book("", "x", series="岩波文庫"))
    assert "number =" not in plain and "collection-number" not in to_csl(Book("", "x", series="岩波文庫"))


@pytest.mark.parametrize("fmt", ["bibtex", "ris", "csl"])
def test_round_trip_keeps_series_joined_once(fmt):
    text = dumps(SERIES, fmt)
    back = loads(text, fmt)[0]
    assert (back.series, back.series_number) == ("岩波新書 新赤版 ; 1994", "1994")
    assert dumps(back, fmt) == text


@pytest.mark.parametrize("text, fmt", [
    ("@book{k, title = {x}, series = {岩波新書 新赤版}, number = {1994}}", "bibtex"),
    ('[{"id": "k", "title": "x", "collection-title": "岩波新書 新赤版", "collection-number": "1994"}]', "csl"),
])
def test_loads_joins_a_separate_number_into_series(text, fmt):
    b = loads(text, fmt)[0]
    assert (b.series, b.series_number) == ("岩波新書 新赤版 ; 1994", "1994")


def test_loads_number_without_series():
    b = loads("@book{k, title = {x}, number = {1994}}", "bibtex")[0]
    assert (b.series, b.series_number) == ("", "1994")


def test_merge_keeps_series_and_number_together():
    obd = (200, json.dumps([{"summary": {"title": "社会学の新地平", "series": "岩波新書 新赤版"}}]))

    def fetch(url, params, timeout):
        return obd if "openbd" in url else SRU if "/api/sru" in url else (404, "")
    b = lookup("9784004319948", fetch=fetch, order=("openbd", "ndl"), merge=True)
    assert (b.series, b.series_number) == ("岩波新書 新赤版 ; 1994", "1994")
    assert b.series_reading == "イワナミ シンショ シンアカバン ; 1994"


# --- OpenSearch fallback -----------------------------------------------------

@pytest.mark.parametrize("sru", [(429, "同時アクセス数の上限"), (503, ""), TimeoutError("x")])
def test_opensearch_fallback_fills_pages_series_and_reading(sru):
    calls = []
    (b,) = search("社会学の新地平", sources=("ndl",), fetch=_search_fetch(sru, calls))
    assert any("/api/opensearch" in u for u in calls)
    assert (b.extent, b.pages, b.size) == ("283p", 283, "")
    assert b.publisher_place == ""  # dcndl:publicationPlace is the country code JP
    assert (b.series, b.series_number) == ("岩波新書 新赤版 ; 1994", "1994")
    assert b.series_reading == "イワナミ シンショ シンアカバン ; 1994"
    assert b.subtitle == "ウェーバーからルーマンへ"


def test_opensearch_extent_with_size_and_irregular_pages():
    from hondana.lookup import _book_from_ndl_item
    b = _book_from_ndl_item("<title>x</title><dc:extent>237p ; 21cm</dc:extent>")
    assert (b.extent, b.pages, b.size) == ("237p ; 21cm", 237, "21cm")
    b = _book_from_ndl_item("<title>x</title><dc:extent>xii, 237p ; 21cm</dc:extent>")
    assert (b.extent, b.pages, b.size) == ("xii, 237p ; 21cm", 0, "21cm")
    b = _book_from_ndl_item("<title>x</title>")
    assert (b.extent, b.pages, b.size) == ("", 0, "")


def test_sru_search_unchanged():
    (b,) = search("社会学の新地平", sources=("ndl",), fetch=_search_fetch(SRU))
    assert (b.extent, b.pages, b.size, b.publisher_place) == ("283p ; 18cm", 283, "18cm", "東京")


# --- series sort -------------------------------------------------------------

def test_sort_by_series_uses_reading_then_number():
    a = Book("1", "a", series="岩波新書 新赤版 ; 10", series_reading="イワナミ シンショ シンアカバン ; 10")
    b = Book("2", "b", series="岩波新書 新赤版 ; 9", series_reading="イワナミ シンショ シンアカバン ; 9")
    c = Book("3", "c", series="講談社現代新書 ; 1", series_reading="コウダンシャ ゲンダイ シンショ ; 1")
    d = Book("4", "d")
    e = Book("5", "e", series="あたらしい叢書")  # no reading: written name
    got = sorted([a, d, c, e, b], key=lambda x: x.sort_key("series"))
    assert [x.isbn for x in got] == ["5", "2", "1", "3", "4"]


def test_sort_by_unknown_key():
    with pytest.raises(ValueError):
        Book("", "x").sort_key("publisher")


@pytest.mark.parametrize("kind", ["article", "periodical", "report", "techreport", "patent", "ARTICLE"])
def test_loads_number_of_an_issue_or_report_is_not_a_series_number(kind):
    # @article number = the journal issue, @techreport number = the report number:
    # neither may come back as a series number (exported as collection-number).
    b = loads("@%s{k, title = {x}, journal = {J}, volume = {12}, number = {3}}" % kind, "bibtex")[0]
    assert (b.series, b.series_number, b.volume) == ("", "", "12")
    assert "collection-number" not in to_csl(b)


@pytest.mark.parametrize("kind", ["book", "inbook", "incollection", "mvbook", "proceedings"])
def test_loads_number_of_a_book_is_still_the_series_number(kind):
    b = loads("@%s{k, title = {x}, series = {岩波新書 新赤版}, number = {1994}}" % kind, "bibtex")[0]
    assert (b.series, b.series_number) == ("岩波新書 新赤版 ; 1994", "1994")
