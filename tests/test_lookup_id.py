"""lookup_id: books without an ISBN, by JP番号 / NDLBibID / NCID."""
import json

import pytest

from hondana import Book, lookup_id, to_bibtex
from hondana.export import citation_key
from hondana.__main__ import main
from hondana.lookup import _book_from_dcndl, _norm_jpno, _norm_ncid, _norm_ndl_bibid, _sru_record_xml


SRU = """<?xml version="1.0"?><searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">
<numberOfRecords>1</numberOfRecords>
<records><record><recordData>
<dcndl:BibResource rdf:about="https://ndlsearch.ndl.go.jp/books/R100000002-I000002041889#material">
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">90035836</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/NDLBibID">000002041889</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">4-00-310101-4</dcterms:identifier>
  <dcterms:title>吾輩は猫である</dcterms:title>
  <dc:title>
    <rdf:Description>
      <rdf:value>吾輩は猫である</rdf:value>
      <dcndl:transcription>ワガハイ ワ ネコ デ アル</dcndl:transcription>
    </rdf:Description>
  </dc:title>
  <dcndl:seriesTitle>
    <rdf:Description><rdf:value>岩波文庫</rdf:value></rdf:Description>
  </dcndl:seriesTitle>
  <dcndl:edition>改版</dcndl:edition>
  <dcterms:creator>
    <foaf:Agent>
      <foaf:name>夏目, 漱石, 1867-1916</foaf:name>
      <dcndl:transcription>ナツメ, ソウセキ, 1867-1916</dcndl:transcription>
    </foaf:Agent>
  </dcterms:creator>
  <dc:creator>夏目漱石 作</dc:creator>
  <dcterms:publisher>
    <foaf:Agent><foaf:name>岩波書店</foaf:name></foaf:Agent>
  </dcterms:publisher>
  <dcterms:date>1990.4</dcterms:date>
  <dcterms:issued rdf:datatype="http://purl.org/dc/terms/W3CDTF">1990</dcterms:issued>
  <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
</dcndl:BibResource>
</recordData></record></records>
</searchRetrieveResponse>
"""

CINII = json.dumps({
    "@graph": [{
        "@id": "https://ci.nii.ac.jp/ncid/BA6465493X#entity",
        "dc:title": [
            {"@value": "吾輩は猫である"},
            {"@value": "ワガハイ ワ ネコ デ アル", "@language": "ja-hrkt"},
        ],
        "dc:creator": "夏目漱石著",
        "dc:publisher": [{"@value": "新潮社"}],
        "dc:date": "2003",
        "prism:publicationDate": ["2003.6"],
        "dc:language": "jpn",
        "cinii:ncid": "BA6465493X",
        "prism:edition": "改版",
        "dcterms:isPartOf": [{"dc:title": "新潮文庫, 74, な-1-1"}],
        "dcterms:hasPart": [{"@id": "urn:isbn:9784101010014"}],
    }]
})


def fake(responses, calls=None):
    def fetch(url, params, timeout):
        if calls is not None:
            calls.append((url, dict(params or {})))
        for k, v in responses.items():
            if k in url:
                if isinstance(v, Exception):
                    raise v
                return v
        return 404, ""
    return fetch


def test_norms():
    assert _norm_jpno("JPNO:90035836") == "90035836"
    assert _norm_jpno("90035836") == "90035836"
    assert _norm_jpno("bad") == ""
    assert _norm_ndl_bibid("000002041889") == "000002041889"
    assert _norm_ndl_bibid("R100000002-I000002041889") == "000002041889"
    assert _norm_ndl_bibid("https://ndlsearch.ndl.go.jp/books/R100000002-I000002041889") == "000002041889"
    assert _norm_ndl_bibid("http://id.ndl.go.jp/bib/000002041889") == "000002041889"
    assert _norm_ncid("ba6465493x") == "BA6465493X"
    assert _norm_ncid("https://ci.nii.ac.jp/ncid/BA6465493X") == "BA6465493X"


def test_sru_parser_fills_fields():
    rec = _sru_record_xml(SRU)[0]
    b = _book_from_dcndl(rec)
    assert b.title == "吾輩は猫である"
    assert b.author == "夏目, 漱石, 1867-1916"
    assert b.publisher == "岩波書店"
    assert b.year == "1990" and b.issued == "1990-04"
    assert b.series == "岩波文庫" and b.edition == "改版"
    assert b.title_reading == "ワガハイ ワ ネコ デ アル"
    assert b.author_reading == "ナツメ, ソウセキ"
    assert b.language == "ja"
    assert b.jpno == "90035836" and b.ndl_bibid == "000002041889"
    assert b.isbn == "9784003101018"
    assert b.contributors == [("夏目, 漱石", "author")]
    assert b.source == "NDL"


def test_lookup_id_jpno():
    calls = []
    b = lookup_id(jpno="90035836", fetch=fake({"sru": (200, SRU)}, calls))
    assert b.title == "吾輩は猫である" and b.jpno == "90035836"
    assert "sru" in calls[0][0] and calls[0][1]["query"] == "jpno=90035836"
    assert calls[0][1].get("onlyBib") == "true"


def test_lookup_id_ndl_bibid_uses_itemno():
    calls = []
    b = lookup_id(ndl_bibid="000002041889", fetch=fake({"sru": (200, SRU)}, calls))
    assert b.ndl_bibid == "000002041889"
    assert calls[0][1]["query"] == "itemno=R100000002-I000002041889"


def test_lookup_id_ndl_bibid_anywhere_fallback():
    miss = (200, """<searchRetrieveResponse><numberOfRecords>0</numberOfRecords></searchRetrieveResponse>""")
    calls = []
    def fetch(url, params, timeout):
        calls.append(params.get("query"))
        q = params.get("query") or ""
        return (200, SRU) if q.startswith("anywhere=") else miss
    b = lookup_id(ndl_bibid="000002041889", fetch=fetch)
    assert b and b.title == "吾輩は猫である"
    assert calls == ["itemno=R100000002-I000002041889", "anywhere=000002041889"]


def test_lookup_id_ncid():
    calls = []
    b = lookup_id(ncid="BA6465493X", fetch=fake({"ci.nii.ac.jp/ncid/": (200, CINII)}, calls))
    assert b.source == "CiNii Books"
    assert b.title == "吾輩は猫である"
    assert b.publisher == "新潮社"
    assert b.ncid == "BA6465493X"
    assert b.isbn == "9784101010014"
    assert b.language == "ja"
    assert b.issued == "2003-06"
    assert b.series == "新潮文庫"
    assert b.title_reading == "ワガハイ ワ ネコ デ アル"
    assert b.contributors == [("夏目漱石", "author")]
    # OpenSearch not used when the record URL works
    assert all("/ncid/" in u for u, _ in calls)


def test_lookup_id_not_found_and_errors():
    assert lookup_id(jpno="99999999", fetch=fake({})) is None
    errs = []
    assert lookup_id(jpno="90035836", fetch=fake({"sru": TimeoutError()}), on_error=lambda n, e: errs.append(n)) is None
    assert errs == ["ndl"]
    with pytest.raises(ValueError, match="exactly one"):
        lookup_id()
    with pytest.raises(ValueError, match="exactly one"):
        lookup_id(jpno="1", ncid="BA6465493X")


def test_citation_key_uses_library_ids():
    assert citation_key(Book(isbn="", title="x", jpno="90035836")) == "jpno90035836"
    assert citation_key(Book(isbn="", title="x", ncid="BA6465493X")) == "ncidBA6465493X"
    assert "isbn" in citation_key(Book(isbn="9784003101018", jpno="90035836"))


def test_cli_jpno(monkeypatch, capsys):
    book = _book_from_dcndl(_sru_record_xml(SRU)[0])
    monkeypatch.setattr("hondana.__main__.lookup_id", lambda **k: book)
    assert main(["lookup", "--jpno", "90035836", "--format", "bibtex"]) == 0
    out = capsys.readouterr().out
    assert "吾輩は猫である" in out and "langid = {japanese}" in out


def test_cli_rejects_isbn_and_jpno_together(capsys):
    assert main(["lookup", "9784003101018", "--jpno", "90035836"]) == 1
    assert "not both" in capsys.readouterr().err
