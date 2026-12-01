"""Series (叢書), volume (巻次) and edition (版): sources, exports, read-back."""
import json

import pytest

from hondana import Book, dumps, loads, lookup, to_bibtex, to_csl, to_ris


def _only(host, resp):
    return lambda url, params, timeout: resp if host in url else (404, "")


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


NDL = _sru("""<dcndl:BibResource>
  <dcterms:title>吾輩は猫である</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>夏目, 漱石, 1867-1916</foaf:name></foaf:Agent></dcterms:creator>
  <dcndl:edition>改版</dcndl:edition>
  <dcndl:seriesTitle><rdf:Description><rdf:value>岩波文庫</rdf:value></rdf:Description></dcndl:seriesTitle>
  <dcterms:publisher><foaf:Agent><foaf:name>岩波書店</foaf:name></foaf:Agent></dcterms:publisher>
</dcndl:BibResource>""")
NDL_VOL = _sru("""<dcndl:BibResource>
  <dcterms:title>ONE PIECE</dcterms:title>
  <dcndl:volume>巻一</dcndl:volume>
  <dcndl:seriesTitle><rdf:Description><rdf:value>ジャンプ・コミックス</rdf:value></rdf:Description></dcndl:seriesTitle>
</dcndl:BibResource>""")


def test_ndl_series_and_edition():
    b = lookup("9784003101018", fetch=_only("ndl", NDL), order=("ndl",))
    assert (b.series, b.volume, b.edition) == ("岩波文庫", "", "改版")


def test_ndl_volume():
    b = lookup("9784088725093", fetch=_only("ndl", NDL_VOL), order=("ndl",))
    assert (b.series, b.volume) == ("ジャンプ・コミックス", "巻一")


def test_openbd_series_volume():
    payload = [{"summary": {"title": "某全集", "series": "某叢書", "volume": "3"},
                "onix": {"DescriptiveDetail": {"EditionStatement": "第2版"}}}]
    b = lookup("9784003101018", fetch=_only("openbd", (200, json.dumps(payload))), order=("openbd",))
    assert (b.series, b.volume, b.edition) == ("某叢書", "3", "第2版")


BOOK = Book(isbn="9784003101018", title="吾輩は猫である", author="夏目, 漱石", publisher="岩波書店",
            year="1990", series="岩波文庫", volume="上", edition="改版")


def test_bibtex():
    t = to_bibtex(BOOK)
    assert "series = {岩波文庫}" in t and "volume = {上}" in t and "edition = {改版}" in t


def test_ris():
    lines = to_ris(BOOK).splitlines()
    assert "T2  - 岩波文庫" in lines and "VL  - 上" in lines and "ET  - 改版" in lines


def test_csl():
    item = to_csl(BOOK)
    assert item["collection-title"] == "岩波文庫"
    assert item["volume"] == "上" and item["edition"] == "改版"


def test_absent_fields_not_written():
    plain = Book(isbn="9784003101018", title="x")
    assert "series" not in to_bibtex(plain)
    assert "T2  -" not in to_ris(plain)
    assert "collection-title" not in to_csl(plain)
    assert "series" not in plain.to_dict()


@pytest.mark.parametrize("fmt", ["bibtex", "ris", "csl"])
def test_round_trip(fmt):
    text = dumps(BOOK, fmt)
    back = loads(text, fmt)[0]
    assert (back.series, back.volume, back.edition) == ("岩波文庫", "上", "改版")
    assert dumps(back, fmt) == text


def test_merge_fills_series_from_ndl():
    obd = (200, json.dumps([{"summary": {"title": "吾輩は猫である", "author": "夏目,漱石"}}]))
    def fetch(url, params, timeout):
        return obd if "openbd" in url else NDL if "ndl" in url else (404, "")
    b = lookup("9784003101018", fetch=fetch, order=("openbd", "ndl"), merge=True)
    assert b.series == "岩波文庫" and b.edition == "改版"
