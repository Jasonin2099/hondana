"""NDL title / author search goes through SRU (OpenSearch only as a fallback)."""
import pytest

from hondana import search
from hondana.lookup import _cql_quote, _ndl_sru_query

HP = """<dcndl:BibResource>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">4-915512-37-1</dcterms:identifier>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>Rowling, J. K, 1965-</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:creator><foaf:Agent><foaf:name>松岡, 佑子</foaf:name><dcndl:transcription>マツオカ, ユウコ</dcndl:transcription></foaf:Agent></dcterms:creator>
  <dc:creator>J.K.ローリング 作</dc:creator>
  <dc:creator>松岡佑子 訳</dc:creator>
  <dcterms:description>原タイトル: Harry Potter and the philosopher's stone</dcterms:description>
  <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
  <dcndl:originalLanguage rdf:datatype="http://purl.org/dc/terms/ISO639-2">eng</dcndl:originalLanguage>
</dcndl:BibResource>"""
ARTICLE = """<dcndl:BibResource><dcterms:title>英国小説『ハリー・ポッターと賢者の石』における魔法</dcterms:title>
  <dc:creator>伊藤 一正</dc:creator></dcndl:BibResource>"""
OTHER = """<dcndl:BibResource><dcterms:title>別の本</dcterms:title><dc:creator>某</dc:creator></dcndl:BibResource>"""

OPENSEARCH = (200, """<rss><channel><item><title>ハリー・ポッターと賢者の石</title>
<dc:creator>Rowling, J. K</dc:creator></item></channel></rss>""")


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


def _fake(sru, opensearch=OPENSEARCH, calls=None):
    def fetch(url, params, timeout):
        if calls is not None:
            calls.append((url, dict(params or {}), timeout))
        res = sru if "/api/sru" in url else opensearch if "/api/opensearch" in url else (404, "")
        if isinstance(res, Exception):
            raise res
        return res
    return fetch


def test_cql_terms_are_quoted_and_escaped():
    assert _cql_quote("AND andy") == '"AND andy"'
    assert _cql_quote('a "b" \\ c') == '"a \\"b\\" \\\\ c"'
    assert _cql_quote("  a \n b ") == '"a b"'
    assert _ndl_sru_query("猫", "ignored", "ignored") == 'anywhere="猫"'
    assert _ndl_sru_query("", "吾輩は猫である", "") == 'title="吾輩は猫である"'
    assert _ndl_sru_query("", "", "夏目") == 'creator="夏目"'
    assert _ndl_sru_query("", "吾輩は猫である", "夏目") == 'title="吾輩は猫である" AND creator="夏目"'


def test_request_shape():
    calls = []
    search(title="吾輩は猫である", author="夏目", sources=("ndl",), limit=10, fetch=_fake(_sru(HP), calls=calls))
    url, params, timeout = calls[0]
    assert url == "https://ndlsearch.ndl.go.jp/api/sru" and len(calls) == 1
    assert params["operation"] == "searchRetrieve" and params["version"] == "1.2"
    assert params["recordSchema"] == "dcndl" and params["onlyBib"] == "true"
    assert params["query"] == 'title="吾輩は猫である" AND creator="夏目"'
    assert timeout == 15


@pytest.mark.parametrize("limit, window", [(1, 50), (10, 50), (12, 60), (30, 100), (50, 100)])
def test_window_is_bigger_than_limit_but_capped(limit, window):
    calls = []
    search("猫", sources=("ndl",), limit=limit, fetch=_fake(_sru(HP), calls=calls))
    assert calls[0][1]["maximumRecords"] == window


def test_hits_carry_what_the_isbn_lookup_gets():
    (b,) = search("ハリー・ポッターと賢者の石", sources=("ndl",), fetch=_fake(_sru(HP)))
    assert b.isbn == "9784915512377" and b.language == "ja"
    assert b.contributors == [("Rowling, J. K", "author"), ("松岡, 佑子", "translator")]
    assert b.original_title == "Harry Potter and the philosopher's stone" and b.original_language == "en"
    assert b.source == "NDL"


def test_window_is_ranked_here_and_cut_to_limit():
    # SRU sends its own (title) order: the exact title comes last.
    hits = search("ハリー・ポッターと賢者の石", sources=("ndl",), limit=2,
                  fetch=_fake(_sru(OTHER, ARTICLE, HP)))
    assert [h.title for h in hits][0] == "ハリー・ポッターと賢者の石"
    assert len(hits) == 2


@pytest.mark.parametrize("sru", [
    (429, "同時アクセス数の上限"), (503, ""), (200, ""), TimeoutError("x"),
])
def test_opensearch_is_used_when_sru_fails(sru):
    calls = []
    hits = search("ハリー", sources=("ndl",), fetch=_fake(sru, calls=calls))
    assert [h.title for h in hits] == ["ハリー・ポッターと賢者の石"]
    urls = [c[0] for c in calls]
    assert "/api/sru" in urls[0] and "/api/opensearch" in urls[-1]


def test_no_fallback_when_sru_answers_with_no_hits():
    calls = []
    hits = search("存在しない書名", sources=("ndl",),
                  fetch=_fake((200, "<searchRetrieveResponse><numberOfRecords>0</numberOfRecords></searchRetrieveResponse>"), calls=calls))
    assert hits == [] and len(calls) == 1


def test_both_failing_is_reported_once():
    errs = []
    hits = search("猫", sources=("ndl",), fetch=_fake(TimeoutError("a"), TimeoutError("b")),
                  on_error=lambda n, e: errs.append((n, str(e))))
    assert hits == [] and errs == [("ndl", "b")]


def test_raw_keeps_the_sru_body():
    (b,) = search("猫", sources=("ndl",), raw=True, fetch=_fake(_sru(HP)))
    assert "<dcndl:BibResource>" in (b.raw or "")


def test_timeout_override_applies_to_sru():
    calls = []
    search("猫", sources=("ndl",), timeouts={"ndl": 40}, fetch=_fake(_sru(HP), calls=calls))
    assert calls[0][2] == 40
