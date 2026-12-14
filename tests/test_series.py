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


def _openbd_payload(summary: "dict[str, str]") -> str:
    return json.dumps([{"summary": dict({"title": "某書"}, **summary),
                        "onix": {"DescriptiveDetail": {"EditionStatement": "第2版"}}}])


def test_openbd_series_number_is_not_the_volume():
    # openBD summary.volume is ONIX Collection PartNumber: the 新書 / 文庫 number
    # (live 2026-12-14: 岩波新書 新赤版 1994, ハヤカワ文庫 SF 2014, 新潮文庫 む-5-29).
    for series, number in (("岩波新書 新赤版", "1994"), ("新潮文庫", "む-5-29"), ("某叢書", "3")):
        body = _openbd_payload({"series": series, "volume": number})
        b = lookup("9784003101018", fetch=_only("openbd", (200, body)), order=("openbd",))
        assert (b.series, b.volume, b.edition) == (f"{series} ; {number}", "", "第2版")
        assert "volume" not in to_csl(b) and "volume =" not in to_bibtex(b)
        assert to_csl(b)["collection-title"] == f"{series} ; {number}"


def test_openbd_series_without_number_or_name():
    cases = (({"series": "岩波文庫", "volume": ""}, ("岩波文庫", "")),
             ({"series": "", "volume": "3"}, ("", "3")),
             ({"series": "岩波新書 ; 1994", "volume": "1994"}, ("岩波新書 ; 1994", "")))
    for summary, want in cases:
        body = _openbd_payload(summary)
        b = lookup("9784003101018", fetch=_only("openbd", (200, body)), order=("openbd",))
        assert (b.series, b.volume) == want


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
