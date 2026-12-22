"""Pages / size, place of publication, subtitle, and exact-main-title ranking.

READABLE below is a live NDL SRU BibResource for isbn=9784873115658
(リーダブルコード, captured 2026-12-05, onlyBib dcndl, trimmed). The search
tests use fixtures only, so nothing here calls NDL.
"""
import json

import pytest

from hondana import Book, dumps, loads, lookup, lookup_id, lookup_many, search, to_bibtex, to_csl, to_ris
from hondana.__main__ import main
from hondana.lookup import _book_from_dcndl, _ndl_extent, _search_rank, _split_subtitle

READABLE = """
<dcndl:BibResource rdf:about="https://ndlsearch.ndl.go.jp/books/R100000002-I023737539#material">
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">22133671</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/NDLBibID">023737539</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">978-4-87311-565-8</dcterms:identifier>
  <dcterms:title>リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック</dcterms:title>
  <dc:title>
    <rdf:Description>
      <rdf:value>リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック</rdf:value>
      <dcndl:transcription>リーダブル コード : ヨリ ヨイ コード オ カク タメ ノ シンプル デ ジッセンテキ ナ テクニック</dcndl:transcription>
    </rdf:Description>
  </dc:title>
  <dcterms:creator>
    <foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/001115262">
      <foaf:name>Boswell, Dustin</foaf:name>
    </foaf:Agent>
  </dcterms:creator>
  <dcterms:creator>
    <foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/01104274">
      <foaf:name>角, 征典</foaf:name>
      <dcndl:transcription>カド, マサノリ</dcndl:transcription>
    </foaf:Agent>
  </dcterms:creator>
  <dc:creator>Dustin Boswell 著</dc:creator>
  <dc:creator>角征典 訳</dc:creator>
  <dcterms:publisher>
    <foaf:Agent>
      <foaf:name>オライリー・ジャパン</foaf:name>
      <dcndl:transcription>オライリージャパン</dcndl:transcription>
      <dcndl:location>東京</dcndl:location>
    </foaf:Agent>
  </dcterms:publisher>
  <dcterms:publisher>
    <foaf:Agent>
      <foaf:name>オーム社 </foaf:name>
      <dcterms:description>発売</dcterms:description>
      <dcndl:location>東京</dcndl:location>
    </foaf:Agent>
  </dcterms:publisher>
  <dcndl:publicationPlace rdf:datatype="http://purl.org/dc/terms/ISO3166">JP</dcndl:publicationPlace>
  <dcterms:date>2012.6</dcterms:date>
  <dcterms:issued rdf:datatype="http://purl.org/dc/terms/W3CDTF">2012</dcterms:issued>
  <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
  <dcterms:extent>237p ; 21cm</dcterms:extent>
</dcndl:BibResource>"""


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


def _fetch(body, calls=None):
    def fetch(url, params, timeout):
        if calls is not None:
            calls.append((url, dict(params or {})))
        return body if "/api/sru" in url else (404, "")
    return fetch


def _bib(title, extra=""):
    return "<dcndl:BibResource><dcterms:title>%s</dcterms:title><dc:creator>某 著</dc:creator>%s</dcndl:BibResource>" % (title, extra)


# --- pages and size -----------------------------------------------------------

def test_live_record_gives_extent_pages_and_size():
    b = _book_from_dcndl(READABLE)
    assert (b.extent, b.pages, b.size) == ("237p ; 21cm", 237, "21cm")


@pytest.mark.parametrize("extent, pages, size", [
    ("237p ; 21cm", 237, "21cm"),
    ("563p ; 15cm", 563, "15cm"),
    ("237p", 237, ""),
    ("237p ; 21cm + CD-ROM1枚", 237, "21cm"),
    ("1,200p ; 30cm", 0, "30cm"),  # a thousands separator is not a plain count
    ("xii, 237p ; 21cm", 0, "21cm"),
    ("421p 図版 ; 19cm", 0, "19cm"),
    ("3冊 ; 22cm", 0, "22cm"),
    ("1冊(ページ付なし) ; 26cm", 0, "26cm"),
    ("25 x 18cm", 0, ""),
    ("237p ; 21 x 15cm", 237, "21 x 15cm"),
    # Live NDL SRU / OpenSearch for 9784101010021 (倫敦塔, checked 2026-12-22)
    # writes the same statement in full-width digits and letters.
    ("２２２ｐ ; １６ｃｍ", 222, "16cm"),
    ("２２２p ; １６cm", 222, "16cm"),
    ("222ｐ ; 16ｃｍ", 222, "16cm"),
    ("２２２ｐ ； １６ｃｍ", 222, "16cm"),
])
def test_extent_parsing(extent, pages, size):
    got = _ndl_extent("<dcterms:extent>%s</dcterms:extent>" % extent)
    assert got == (extent, pages, size)


def test_fullwidth_extent_keeps_the_raw_string():
    raw = "２２２ｐ ; １６ｃｍ"
    assert _ndl_extent("<dcterms:extent>%s</dcterms:extent>" % raw) == (raw, 222, "16cm")
    from hondana.lookup import _book_from_ndl_item
    b = _book_from_ndl_item("<title>倫敦塔</title><dc:extent>%s</dc:extent>" % raw)
    assert (b.extent, b.pages, b.size) == (raw, 222, "16cm")


def test_no_extent():
    assert _ndl_extent("<dcterms:title>x</dcterms:title>") == ("", 0, "")
    b = _book_from_dcndl(_bib("本"))
    assert (b.extent, b.pages, b.size) == ("", 0, "")
    assert "pages" not in b.to_dict() and "extent" not in b.to_dict()


def test_pages_and_size_export():
    b = _book_from_dcndl(READABLE)
    bib = to_bibtex(b)
    assert "pagetotal = {237}" in bib
    csl = to_csl(b)
    assert csl["number-of-pages"] == "237" and csl["dimensions"] == "21cm"
    assert "237" not in to_ris(b).replace("2012", "").replace("23737539", "")  # RIS has no total-pages tag
    # nothing is written for a book without them
    plain = Book("9784003101018", "本")
    assert "pagetotal" not in to_bibtex(plain)
    assert "number-of-pages" not in to_csl(plain) and "dimensions" not in to_csl(plain)


def test_pages_read_back():
    b = _book_from_dcndl(READABLE)
    for fmt in ("bibtex", "csl"):
        back = loads(dumps(b, fmt))[0]
        assert back.pages == 237, fmt
    assert loads(dumps(b, "csl"))[0].size == "21cm"
    assert loads("@book{k, title = {x}, pagetotal = {xii}}")[0].pages == 0


def test_to_dict_has_the_new_fields_only_when_set():
    d = _book_from_dcndl(READABLE).to_dict()
    assert d["extent"] == "237p ; 21cm" and d["pages"] == 237 and d["size"] == "21cm"
    assert d["publisher_place"] == "東京" and d["subtitle"].startswith("より良い")
    json.dumps(d, ensure_ascii=False)


# --- place of publication -----------------------------------------------------

def test_publisher_place_is_the_first_publishers():
    b = _book_from_dcndl(READABLE)
    assert b.publisher == "オライリー・ジャパン、オーム社"
    assert b.publisher_place == "東京"


def test_place_is_not_taken_from_a_later_publisher():
    xml = _bib("本", "<dcterms:publisher><foaf:Agent><foaf:name>甲社</foaf:name></foaf:Agent></dcterms:publisher>"
                    "<dcterms:publisher><foaf:Agent><foaf:name>乙社</foaf:name><dcndl:location>大阪</dcndl:location></foaf:Agent></dcterms:publisher>")
    assert _book_from_dcndl(xml).publisher_place == ""


def test_no_publisher_no_place():
    assert _book_from_dcndl(_bib("本")).publisher_place == ""


def test_place_export_and_read_back():
    b = Book("9784003101018", "吾輩は猫である", publisher="岩波書店", year="1990", publisher_place="東京")
    assert "address = {東京}" in to_bibtex(b)
    assert "CY  - 東京" in to_ris(b)
    assert to_csl(b)["publisher-place"] == "東京"
    for fmt in ("bibtex", "ris", "csl"):
        assert loads(dumps(b, fmt))[0].publisher_place == "東京", fmt
    assert loads("@book{k, title = {x}, location = {Kyoto}}")[0].publisher_place == "Kyoto"
    plain = Book("", "x")
    assert "address" not in to_bibtex(plain) and "CY" not in to_ris(plain) and "publisher-place" not in to_csl(plain)


# --- subtitle -----------------------------------------------------------------

@pytest.mark.parametrize("title, sub", [
    ("リーダブルコード : より良いコード", "より良いコード"),
    ("A : B : C", "B : C"),
    ("Re:ゼロから始める異世界生活", ""),
    ("A: B", ""),
    ("A :B", ""),
    (" : B", ""),
    ("A : ", ""),
    ("", ""),
    ("吾輩は猫である", ""),
])
def test_split_subtitle_only_on_the_isbd_separator(title, sub):
    assert _split_subtitle(title) == sub


def test_live_record_subtitle_and_title_unchanged():
    b = _book_from_dcndl(READABLE)
    assert b.title == "リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック"
    assert b.subtitle == "より良いコードを書くためのシンプルで実践的なテクニック"
    assert b.main_title == "リーダブルコード"


def test_main_title_needs_a_matching_subtitle():
    assert Book("", "A : B").main_title == "A : B"
    assert Book("", "A : B", subtitle="C").main_title == "A : B"
    assert Book("", "A : B", subtitle="B").main_title == "A"
    assert Book("", "A：B", subtitle="B").main_title == "A"


def test_subtitle_export():
    b = _book_from_dcndl(READABLE)
    bib = to_bibtex(b)
    assert "title = {リーダブルコード}" in bib
    assert "subtitle = {より良いコードを書くためのシンプルで実践的なテクニック}" in bib
    csl = to_csl(b)
    assert csl["title"] == b.title and csl["title-short"] == "リーダブルコード"
    assert f"TI  - {b.title}" in to_ris(b)  # RIS keeps the whole title
    assert "subtitle" not in to_ris(b)


def test_without_a_subtitle_the_export_is_unchanged():
    b = Book("", "リーダブルコード : より良いコード")  # e.g. a hand-made or openBD record: never guessed
    assert "title = {リーダブルコード : より良いコード}" in to_bibtex(b)
    assert "subtitle" not in to_bibtex(b) and "title-short" not in to_csl(b)


def test_subtitle_read_back():
    b = _book_from_dcndl(READABLE)
    for fmt in ("bibtex", "csl"):
        back = loads(dumps(b, fmt))[0]
        assert back.title == b.title and back.subtitle == b.subtitle, fmt
        assert back.main_title == "リーダブルコード", fmt
    assert loads(dumps(b, "ris"))[0].subtitle == ""
    # a title-short that is not the head of the title is left alone
    assert loads('{"title": "A : B", "title-short": "Z"}')[0].subtitle == ""
    assert loads('{"title": "A", "title-short": "A"}')[0].title == "A"
    assert loads("@book{k, subtitle = {only}}")[0].subtitle == ""


def test_ndl_lookup_splits_by_default_and_can_opt_out():
    f = _fetch(_sru(READABLE))
    on = lookup("9784873115658", fetch=f, order=("ndl",))
    assert on.subtitle and on.pages == 237 and on.publisher_place == "東京"
    off = lookup("9784873115658", fetch=f, order=("ndl",), split_subtitle=False)
    assert off.subtitle == "" and off.title == on.title and off.pages == 237
    assert "title = {リーダブルコード : より良い" in to_bibtex(off)
    assert "title-short" not in to_csl(off)
    many = lookup_many(["9784873115658"], fetch=f, order=("ndl",), split_subtitle=False)
    assert many[0].subtitle == ""
    assert lookup_many(["9784873115658"], fetch=f, order=("ndl",))[0].subtitle


def test_lookup_id_and_search_opt_out():
    f = _fetch(_sru(READABLE))
    assert lookup_id(jpno="22133671", fetch=f).subtitle
    assert lookup_id(jpno="22133671", fetch=f, split_subtitle=False).subtitle == ""
    assert search("リーダブルコード", sources=("ndl",), fetch=f)[0].subtitle
    assert search("リーダブルコード", sources=("ndl",), fetch=f, split_subtitle=False)[0].subtitle == ""


def test_merge_keeps_a_subtitle_only_with_its_own_title():
    def fetch(url, params, timeout):
        if "openbd" in url:
            return 200, json.dumps([{"summary": {"isbn": "9784873115658", "title": "リーダブルコード", "author": "角征典", "publisher": "オライリー・ジャパン", "pubdate": "201206"}}])
        return _sru(READABLE) if "/api/sru" in url else (404, "")
    b = lookup("9784873115658", fetch=fetch, order=("openbd", "ndl"), merge=True)
    assert b.title == "リーダブルコード"
    assert b.subtitle == ""  # NDL's subtitle belongs to NDL's longer title, which was not used
    assert b.pages == 237 and b.publisher_place == "東京"  # the plain fields are filled from NDL


@pytest.mark.parametrize("extra, split", [([], True), (["--no-split-subtitle"], False)])
def test_cli_flag_reaches_lookup_search_and_lookup_id(monkeypatch, extra, split):
    import hondana.__main__ as cli
    seen = {}

    def spy(name, result):
        def fn(*a, **kw):
            seen[name] = kw["split_subtitle"]
            return result
        return fn
    monkeypatch.setattr(cli, "lookup_many", spy("lookup", [None]))
    monkeypatch.setattr(cli, "search", spy("search", []))
    monkeypatch.setattr(cli, "lookup_id", spy("id", None))
    main(["lookup", "9784873115658", *extra])
    main(["search", "猫", *extra])
    main(["lookup", "--jpno", "22133671", *extra])
    assert seen == {"lookup": split, "search": split, "id": split}


def test_cli_bibtex_output_splits_by_default(monkeypatch, capsys):
    import hondana.__main__ as cli
    monkeypatch.setattr(cli, "lookup_many", lambda isbns, **kw: [_book_from_dcndl(READABLE)])
    main(["lookup", "9784873115658", "--format", "bibtex"])
    assert "subtitle = {" in capsys.readouterr().out


# --- search: exact main title first -------------------------------------------

def test_exact_main_title_ranks_before_partial_matches():
    anthology = _bib("赤い実 : ほか")  # contains no title match at all
    contains = _bib("英国小説『吾輩は猫である』における風刺")
    starts = _bib("吾輩は猫である論")
    main_exact = _bib("吾輩は猫である : 現代語訳")
    full_exact = _bib("吾輩は猫である")
    sru = _sru(anthology, contains, starts, main_exact, full_exact)
    hits = search("吾輩は猫である", sources=("ndl",), fetch=_fetch(sru), limit=5)
    assert [h.title for h in hits] == [
        "吾輩は猫である", "吾輩は猫である : 現代語訳", "吾輩は猫である論",
        "英国小説『吾輩は猫である』における風刺", "赤い実 : ほか",
    ]


def test_main_title_match_ignores_width_and_spacing_through_fold():
    b = Book("", "ＲＥＡＤＡＢＬＥ : sub")
    assert _search_rank(b, "readable", "", "")[0] == 1
    assert _search_rank(Book("", "readable"), "readable", "", "")[0] == 0
    assert _search_rank(Book("", "readable guide"), "readable", "", "")[0] == 2


def test_ranking_does_not_depend_on_the_opt_out():
    sru = _sru(_bib("吾輩は猫である論"), _bib("吾輩は猫である : 現代語訳"))
    on = search("吾輩は猫である", sources=("ndl",), fetch=_fetch(sru))
    off = search("吾輩は猫である", sources=("ndl",), fetch=_fetch(sru), split_subtitle=False)
    assert [h.title for h in on] == [h.title for h in off] == ["吾輩は猫である : 現代語訳", "吾輩は猫である論"]


def test_one_request_per_search_no_extra_probe():
    calls = []
    search("吾輩は猫である", sources=("ndl",), fetch=_fetch(_sru(_bib("吾輩は猫である")), calls))
    assert len(calls) == 1 and calls[0][1]["query"] == 'anywhere="吾輩は猫である"'
