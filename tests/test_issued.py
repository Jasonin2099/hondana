"""Publication month (Book.issued, YYYY-MM): sources, exports, read-back."""
import json

import pytest

from hondana import Book, dumps, loads, lookup, to_bibtex, to_csl, to_ris
from hondana.lookup import issued_month


@pytest.mark.parametrize("text, expected", [
    ("200306", "2003-06"),        # openBD pubdate
    ("20030610", "2003-06"),
    ("2003.6", "2003-06"),        # NDL dcterms:issued
    ("1999.12", "1999-12"),
    ("2003-06-10", "2003-06"),    # Google Books
    ("2003/6", "2003-06"),
    ("2003年6月", "2003-06"),
    ("2003", ""),
    ("2003.13", ""),
    ("200300", ""),
    ("", ""),
])
def test_issued_month(text, expected):
    assert issued_month(text) == expected


def _only(host, resp):
    return lambda url, params, timeout: resp if host in url else (404, "")


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


def test_openbd_and_ndl_issued():
    obd = (200, json.dumps([{"summary": {"title": "吾輩は猫である", "pubdate": "200306"}}]))
    assert lookup("9784101010014", fetch=_only("openbd", obd), order=("openbd",)).issued == "2003-06"
    ndl = _sru("""<dcndl:BibResource>
      <dcterms:title>吾輩は猫である</dcterms:title>
      <dcterms:date>2003.6</dcterms:date>
    </dcndl:BibResource>""")
    b = lookup("9784101010014", fetch=_only("ndl", ndl), order=("ndl",))
    assert (b.year, b.issued) == ("2003", "2003-06")


def test_year_only_source_has_no_issued():
    ndl = _sru("""<dcndl:BibResource>
      <dcterms:title>x</dcterms:title>
      <dcterms:issued>1990</dcterms:issued>
    </dcndl:BibResource>""")
    b = lookup("9784003101018", fetch=_only("ndl", ndl), order=("ndl",))
    assert b.issued == "" and "issued" not in b.to_dict()


BOOK = Book(isbn="9784101010014", title="吾輩は猫である", author="夏目, 漱石", publisher="新潮社",
            year="2003", issued="2003-06")


def test_bibtex_month_macro():
    t = to_bibtex(BOOK)
    assert "year = {2003}" in t and "  month = jun" in t


def test_ris_da():
    assert "DA  - 2003/06" in to_ris(BOOK).splitlines()


def test_csl_date_parts():
    assert to_csl(BOOK)["issued"] == {"date-parts": [[2003, 6]]}


def test_month_dropped_when_year_disagrees():
    b = Book(isbn="9784101010014", title="x", year="2004", issued="2003-06")
    assert "month" not in to_bibtex(b)
    assert to_csl(b)["issued"] == {"date-parts": [[2004]]}


def test_issued_alone_gives_year():
    b = Book(isbn="9784101010014", title="x", issued="2003-06")
    assert to_csl(b)["issued"] == {"date-parts": [[2003, 6]]}


@pytest.mark.parametrize("fmt", ["bibtex", "ris", "csl"])
def test_round_trip(fmt):
    text = dumps(BOOK, fmt)
    back = loads(text, fmt)[0]
    assert back.issued == "2003-06"
    assert dumps(back, fmt) == text


@pytest.mark.parametrize("text", [
    "@book{a, title = {x}, year = {2003}, month = {6}}",
    "@book{a, title = {x}, year = 2003, month = June}",
    "@book{a, title = {x}, date = {2003-06-10}}",
])
def test_bibtex_month_forms(text):
    assert loads(text, "bibtex")[0].issued == "2003-06"
