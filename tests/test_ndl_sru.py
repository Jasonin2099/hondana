"""ISBN lookups at NDL go through SRU, so Book.language is filled in.

The bibliographic record below is a live NDL SRU response for
isbn=9784003101018 (吾輩は猫である, captured 2026-12-01, onlyBib dcndl).
OpenSearch for the same ISBN typically omits dcterms:language.
"""
import pytest

from hondana import lookup
from hondana.lookup import _book_from_dcndl, _sru_record_xml


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


# Live NDL SRU BibResource for ISBN 4-00-310101-4 / 9784003101018 (indented as returned).
NEKO_BIB = """
<dcndl:BibResource rdf:about="https://ndlsearch.ndl.go.jp/books/R100000002-I000002041889#material">
  <rdfs:seeAlso rdf:resource="http://id.ndl.go.jp/jpno/90035836"/>
  <rdfs:seeAlso rdf:resource="http://id.ndl.go.jp/bib/000002041889"/>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">90035836</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/NDLBibID">000002041889</dcterms:identifier>
  <rdfs:seeAlso rdf:resource="http://iss.ndl.go.jp/isbn/4003101014"/>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">4-00-310101-4</dcterms:identifier>
  <dcterms:title>吾輩は猫である</dcterms:title>
  <dc:title>
    <rdf:Description>
      <rdf:value>吾輩は猫である</rdf:value>
      <dcndl:transcription>ワガハイ ワ ネコ デ アル</dcndl:transcription>
    </rdf:Description>
  </dc:title>
  <dcndl:seriesTitle>
    <rdf:Description>
      <rdf:value>岩波文庫</rdf:value>
    </rdf:Description>
  </dcndl:seriesTitle>
  <dcndl:edition>改版</dcndl:edition>
  <dcterms:creator>
    <foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00054222">
      <foaf:name>夏目, 漱石, 1867-1916</foaf:name>
      <dcndl:transcription>ナツメ, ソウセキ, 1867-1916</dcndl:transcription>
    </foaf:Agent>
  </dcterms:creator>
  <dc:creator>夏目漱石 作</dc:creator>
  <dcterms:publisher>
    <foaf:Agent>
      <foaf:name>岩波書店</foaf:name>
      <dcndl:location>東京</dcndl:location>
    </foaf:Agent>
  </dcterms:publisher>
  <dcndl:publicationPlace rdf:datatype="http://purl.org/dc/terms/ISO3166">JP</dcndl:publicationPlace>
  <dcterms:date>1990.4</dcterms:date>
  <dcterms:issued rdf:datatype="http://purl.org/dc/terms/W3CDTF">1990</dcterms:issued>
  <dcterms:subject rdf:resource="http://id.ndl.go.jp/class/ndlc/KH426"/>
  <dc:subject rdf:datatype="http://ndl.go.jp/dcndl/terms/NDC8">913.6</dc:subject>
  <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
  <dcndl:price>410円 (税込)</dcndl:price>
  <dcterms:extent>563p ; 15cm</dcterms:extent>
  <dcndl:materialType rdf:resource="http://ndl.go.jp/ndltype/Book" rdfs:label="図書"/>
  <dcterms:audience>一般</dcterms:audience>
  <rdfs:seeAlso rdf:resource="https://ndlsearch.ndl.go.jp/books/R100000002-I000002041889"/>
</dcndl:BibResource>
"""


def _only(resp, calls=None):
    def fetch(url, params, timeout):
        if calls is not None:
            calls.append((url, dict(params or {}), timeout))
        if "ndlsearch" in url:
            if isinstance(resp, Exception):
                raise resp
            return resp
        return 404, ""
    return fetch


def test_live_sru_record_fills_language_and_other_fields():
    rec = _sru_record_xml(_sru(NEKO_BIB)[1])[0]
    b = _book_from_dcndl(rec)
    assert b.title == "吾輩は猫である"
    assert b.author == "夏目, 漱石, 1867-1916"
    assert b.publisher == "岩波書店"
    assert b.year == "1990" and b.issued == "1990-04"
    assert b.language == "ja"
    assert b.isbn == "9784003101018"
    assert b.jpno == "90035836" and b.ndl_bibid == "000002041889"
    assert b.series == "岩波文庫" and b.edition == "改版"
    assert b.title_reading == "ワガハイ ワ ネコ デ アル"
    assert b.author_reading == "ナツメ, ソウセキ"
    assert b.contributors == [("夏目, 漱石", "author")]
    assert b.source == "NDL"


def test_lookup_isbn_calls_sru_not_opensearch():
    calls = []
    b = lookup("9784003101018", fetch=_only(_sru(NEKO_BIB), calls), order=("ndl",))
    assert b.language == "ja" and b.title == "吾輩は猫である"
    assert b.isbn == "9784003101018"  # the ISBN we asked for, not only the ISBN-10 on the record
    url, params, timeout = calls[0]
    assert url == "https://ndlsearch.ndl.go.jp/api/sru"
    assert "opensearch" not in url
    assert params["query"] == "isbn=9784003101018"
    assert params["recordSchema"] == "dcndl"
    assert params["onlyBib"] == "true"
    assert params["recordPacking"] == "xml"
    assert timeout == 15


def test_lookup_isbn_keeps_requested_isbn_when_record_has_isbn10():
    # already covered above; also a record with no identifier at all
    bib = """<dcndl:BibResource>
      <dcterms:title>吾輩は猫である</dcterms:title>
      <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
    </dcndl:BibResource>"""
    b = lookup("9784003101018", fetch=_only(_sru(bib)), order=("ndl",))
    assert b.isbn == "9784003101018" and b.language == "ja"


def test_sru_failure_returns_none_and_timeouts_are_reported():
    assert lookup("9784003101018", fetch=_only((404, "")), order=("ndl",)) is None
    assert lookup("9784003101018", fetch=_only((429, "同時アクセス数の上限")), order=("ndl",)) is None
    assert lookup("9784003101018", fetch=_only((200, "<searchRetrieveResponse><numberOfRecords>0</numberOfRecords></searchRetrieveResponse>")), order=("ndl",)) is None
    errs = []
    assert lookup(
        "9784003101018",
        fetch=_only(TimeoutError("x")),
        order=("ndl",),
        on_error=lambda n, e: errs.append((n, type(e).__name__)),
    ) is None
    assert errs == [("ndl", "TimeoutError")]


def test_prefers_the_record_that_has_language():
    bare = """<dcndl:BibResource>
      <dcterms:title>吾輩は猫である</dcterms:title>
      <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">4-00-310101-4</dcterms:identifier>
    </dcndl:BibResource>"""
    calls = []
    b = lookup("9784003101018", fetch=_only(_sru(bare, NEKO_BIB), calls), order=("ndl",))
    assert b.language == "ja" and b.edition == "改版"
    assert calls[0][1]["maximumRecords"] == 5


def test_search_still_uses_opensearch():
    from hondana import search
    calls = []
    rss = (200, """<rss><item>
        <title>吾輩は猫である</title>
        <dc:creator>夏目, 漱石</dc:creator>
        <language>ja</language>
    </item></rss>""")

    def fetch(url, params, timeout):
        calls.append((url, dict(params or {})))
        if "ndlsearch" in url:
            return rss
        return 404, ""

    hits = search("吾輩は猫である", fetch=fetch, sources=("ndl",), limit=1)
    assert hits and hits[0].title == "吾輩は猫である"
    assert hits[0].language == ""  # RSS <language> is not the book
    assert "/api/opensearch" in calls[0][0]
    assert "/api/sru" not in calls[0][0]
