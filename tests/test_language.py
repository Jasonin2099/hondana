"""Book.language from NDL / Google Books, and its export / round-trip."""
import json

import pytest

from hondana import Book, dumps, loads, lookup, to_bibtex, to_csl, to_ris
from hondana.lookup import language_tag


@pytest.mark.parametrize("raw, tag", [
    ("jpn", "ja"),
    ("eng", "en"),
    ("chi", "zh"),
    ("ja", "ja"),
    ("zh-CN", "zh-CN"),
    ("Japanese", "ja"),
    ("japanese", "ja"),
    ("/languages/jpn", "ja"),
    ("", ""),
    ("xyz", ""),
])
def test_language_tag(raw, tag):
    assert language_tag(raw) == tag


def _only(host, resp):
    return lambda url, params, timeout: resp if host in url else (404, "")


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


NDL_JA = _sru("""<dcndl:BibResource>
  <dcterms:title>吾輩は猫である</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>夏目, 漱石</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
  <dcterms:publisher><foaf:Agent><foaf:name>岩波書店</foaf:name></foaf:Agent></dcterms:publisher>
  <dcterms:date>1990.4</dcterms:date>
</dcndl:BibResource>""")
GB_EN = (200, json.dumps({"items": [{"volumeInfo": {
    "title": "Crime and Punishment", "authors": ["Fyodor Dostoyevsky"],
    "publisher": "Penguin", "publishedDate": "2003", "language": "en",
}}]}))


def test_ndl_iso639_2_becomes_bcp47():
    b = lookup("9784003101018", fetch=_only("ndl", NDL_JA), order=("ndl",))
    assert b.language == "ja"
    assert b.to_dict()["language"] == "ja"


def test_google_books_language():
    b = lookup("9780140449136", fetch=_only("googleapis", GB_EN), order=("google",))
    assert b.language == "en"


def test_language_absent_from_dict_when_missing():
    assert "language" not in Book(isbn="1", title="x").to_dict()


BOOK = Book(isbn="9784003101018", title="吾輩は猫である", author="夏目, 漱石",
            publisher="岩波書店", year="1990", language="ja")


def test_bibtex_langid_is_babel_name():
    text = to_bibtex(BOOK)
    assert "langid = {japanese}" in text
    assert "langid" not in to_bibtex(Book(isbn="1", title="x"))


def test_ris_and_csl_use_bcp47():
    assert "LA  - ja" in to_ris(BOOK).splitlines()
    assert to_csl(BOOK)["language"] == "ja"


@pytest.mark.parametrize("fmt", ["bibtex", "ris", "csl"])
def test_language_round_trip(fmt):
    text = dumps(BOOK, fmt)
    back = loads(text, fmt)[0]
    assert back.language == "ja"
    assert dumps(back, fmt) == text


def test_default_lookup_fills_language_from_the_extra_ndl_request():
    obd = (200, json.dumps([{"summary": {"title": "吾輩は猫である", "author": "夏目漱石"}}]))
    def fetch(url, params, timeout):
        return obd if "openbd" in url else NDL_JA if "ndl" in url else (404, "")
    b = lookup("9784003101018", fetch=fetch, order=("openbd", "ndl"))
    assert b.language == "ja" and b.source == "openBD+NDL"


def test_merge_fills_language_from_ndl():
    obd = (200, json.dumps([{"summary": {"title": "吾輩は猫である", "author": "夏目漱石"}}]))
    def fetch(url, params, timeout):
        return obd if "openbd" in url else NDL_JA if "ndl" in url else (404, "")
    b = lookup("9784003101018", fetch=fetch, order=("openbd", "ndl"), merge=True)
    assert b.language == "ja" and "openBD" in b.source and "NDL" in b.source


def test_rss_language_tag_is_not_the_book():
    """OpenSearch title search may carry <language>ja</language>; that is not the book."""
    from hondana.lookup import _book_from_ndl_item
    item = """<title>吾輩は猫である</title><language>ja</language>
<dc:creator>夏目, 漱石</dc:creator><dc:publisher>岩波書店</dc:publisher>"""
    b = _book_from_ndl_item(item)
    assert b is not None and b.language == "" and "language" not in b.to_dict()
