"""Original title of translated works (NDL 原タイトル / originalLanguage).

The record below is a live NDL SRU response for isbn=9784915512377
(ハリー・ポッターと賢者の石, captured 2026-12-03, onlyBib dcndl, trimmed).
"""
import json

import pytest

from hondana import Book, dumps, loads, lookup, to_bibtex, to_csl, to_ris
from hondana.lookup import _book_from_dcndl, _sru_record_xml

HP_BIB = """
<dcndl:BibResource rdf:about="https://ndlsearch.ndl.go.jp/books/R100000002-I000002844874#material">
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">20016863</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">4-915512-37-1</dcterms:identifier>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dc:title>
    <rdf:Description>
      <rdf:value>ハリー・ポッターと賢者の石</rdf:value>
      <dcndl:transcription>ハリー ポッター ト ケンジャ ノ イシ</dcndl:transcription>
    </rdf:Description>
  </dc:title>
  <dcndl:alternative>
    <rdf:Description>
      <rdf:value>Harry Potter and the philosopher's stone</rdf:value>
    </rdf:Description>
  </dcndl:alternative>
  <dcterms:creator>
    <foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00765052">
      <foaf:name>Rowling, J. K, 1965-</foaf:name>
    </foaf:Agent>
  </dcterms:creator>
  <dcterms:creator>
    <foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00732445">
      <foaf:name>松岡, 佑子</foaf:name>
      <dcndl:transcription>マツオカ, ユウコ</dcndl:transcription>
    </foaf:Agent>
  </dcterms:creator>
  <dc:creator>J.K.ローリング 作</dc:creator>
  <dc:creator>松岡佑子 訳</dc:creator>
  <dcterms:publisher>
    <foaf:Agent><foaf:name>静山社</foaf:name></foaf:Agent>
  </dcterms:publisher>
  <dcterms:date>1999.12</dcterms:date>
  <dcterms:description>原タイトル: Harry Potter and the philosopher's stone</dcterms:description>
  <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
  <dcndl:originalLanguage rdf:datatype="http://purl.org/dc/terms/ISO639-2">eng</dcndl:originalLanguage>
</dcndl:BibResource>
"""


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


def _book():
    return _book_from_dcndl(_sru_record_xml(_sru(HP_BIB)[1])[0])


def test_ndl_original_title_and_language():
    b = _book()
    assert b.original_title == "Harry Potter and the philosopher's stone"
    assert b.original_language == "en"
    assert b.language == "ja"


def test_alternative_title_alone_is_not_an_original_title():
    bib = HP_BIB.replace(
        "<dcterms:description>原タイトル: Harry Potter and the philosopher's stone</dcterms:description>", "")
    b = _book_from_dcndl(bib)
    assert b.original_title == "" and b.original_language == ""


def test_other_notes_are_ignored_and_language_needs_a_title():
    bib = """<dcndl:BibResource><dcterms:title>某書</dcterms:title>
      <dcterms:description>type : book</dcterms:description>
      <dcterms:description>付: 索引</dcterms:description>
      <dcndl:originalLanguage rdf:datatype="http://purl.org/dc/terms/ISO639-2">eng</dcndl:originalLanguage>
    </dcndl:BibResource>"""
    b = _book_from_dcndl(bib)
    assert b.original_title == "" and b.original_language == ""


def test_original_title_found_among_several_notes_and_whitespace_folded():
    bib = """<dcndl:BibResource><dcterms:title>某書</dcterms:title>
      <dcterms:description>type : book</dcterms:description>
      <dcterms:description>原タイトル:  Der   Process
      </dcterms:description>
      <dcndl:originalLanguage rdf:datatype="http://purl.org/dc/terms/ISO639-2">ger</dcndl:originalLanguage>
    </dcndl:BibResource>"""
    b = _book_from_dcndl(bib)
    assert b.original_title == "Der Process" and b.original_language == "de"


def test_to_dict_has_the_fields_only_when_set():
    d = _book().to_dict()
    assert d["original_title"].startswith("Harry Potter") and d["original_language"] == "en"
    d = Book(isbn="1", title="x").to_dict()
    assert "original_title" not in d and "original_language" not in d


def test_bibtex_origtitle_and_origlanguage():
    text = to_bibtex(_book())
    assert "origtitle = {Harry Potter and the philosopher's stone}" in text
    assert "origlanguage = {english}" in text
    assert text.index("title =") < text.index("origtitle") < text.index("translator")
    plain = to_bibtex(Book(isbn="9784003101018", title="吾輩は猫である"))
    assert "orig" not in plain


def test_csl_original_title_and_ris_has_none():
    assert to_csl(_book())["original-title"] == "Harry Potter and the philosopher's stone"
    assert "original-title" not in to_csl(Book(isbn="1", title="x"))
    assert "Harry Potter and" not in to_ris(_book())


@pytest.mark.parametrize("fmt", ["bibtex", "csl"])
def test_round_trip(fmt):
    book = _book()
    text = dumps(book, fmt)
    back = loads(text, fmt)[0]
    assert back.original_title == book.original_title
    if fmt == "bibtex":
        assert back.original_language == "en"
    assert dumps(back, fmt) == text


def test_bibtex_special_characters_in_original_title_round_trip():
    b = Book(isbn="9784003101018", title="某書", original_title="R&D {draft} 50% #1", original_language="en")
    back = loads(to_bibtex(b), "bibtex")[0]
    assert back.original_title == "R&D {draft} 50% #1"


# --- lookup ----------------------------------------------------------------

OPENBD_TRANSLATION = (200, json.dumps([{"summary": {"title": "ハリー・ポッターと賢者の石", "author": "J.K.ローリング"},
    "onix": {"DescriptiveDetail": {"Contributor": [
        {"ContributorRole": ["A01"], "PersonName": {"content": "J.K.ローリング"}},
        {"ContributorRole": ["B06"], "PersonName": {"content": "松岡佑子"}},
    ]}}}]))


def _log(calls):
    def fetch(url, params, timeout):
        calls.append(url)
        if "openbd" in url:
            return OPENBD_TRANSLATION
        if "ndlsearch" in url:
            return _sru(HP_BIB)
        return 404, ""
    return fetch


def test_default_lookup_asks_ndl_once_for_the_original_title_of_a_translation():
    calls = []
    b = lookup("9784915512377", fetch=_log(calls))
    assert b.original_title == "Harry Potter and the philosopher's stone"
    assert b.original_language == "en"
    assert b.source == "openBD+NDL"
    assert b.contributors == [("J.K.ローリング", "author"), ("松岡佑子", "translator")]  # openBD's roles kept
    assert len(calls) == 2


def test_ndl_not_asked_again_when_it_already_answered():
    calls = []
    b = lookup("9784915512377", fetch=_log(calls), order=("ndl", "openbd"))
    assert b.original_title.startswith("Harry Potter") and b.source == "NDL"
    assert len(calls) == 1


def test_order_without_ndl_skips_it():
    calls = []
    b = lookup("9784915512377", fetch=_log(calls), order=("openbd",))
    assert b.original_title == "" and len(calls) == 1


def test_ndl_failure_keeps_openbd_record():
    errs = []
    def fetch(url, params, timeout):
        if "openbd" in url:
            return OPENBD_TRANSLATION
        raise TimeoutError("x")
    b = lookup("9784915512377", fetch=fetch, on_error=lambda n, e: errs.append(n))
    assert b.source == "openBD" and b.original_title == "" and errs == ["ndl"]


def test_merge_fills_original_title():
    b = lookup("9784915512377", fetch=_log([]), order=("openbd", "ndl"), merge=True)
    assert b.original_title.startswith("Harry Potter") and b.original_language == "en"
