"""Batch 12: missing fields from the extra NDL request, and openBD Language."""
import json

from hondana import dumps, loads, lookup, to_bibtex, to_csl, to_ris
from hondana.__main__ import _format_table
from hondana.lookup import _openbd_languages

ISBN = "9784873115658"
READABLE_TITLE = "リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック"
READABLE_SUB = "より良いコードを書くためのシンプルで実践的なテクニック"

READABLE_NDL = """<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">22133671</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/NDLBibID">023737539</dcterms:identifier>
  <dcterms:title>リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック</dcterms:title>
  <dc:title>
    <rdf:Description>
      <rdf:value>リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック</rdf:value>
      <dcndl:transcription>リーダブル コード : ヨリ ヨイ コード オ カク タメ ノ シンプル デ ジッセンテキ ナ テクニック</dcndl:transcription>
    </rdf:Description>
  </dc:title>
  <dcterms:creator>
    <foaf:Agent><foaf:name>Boswell, Dustin</foaf:name></foaf:Agent>
  </dcterms:creator>
  <dcterms:creator>
    <foaf:Agent>
      <foaf:name>角, 征典</foaf:name>
      <dcndl:transcription>カド, マサノリ</dcndl:transcription>
    </foaf:Agent>
  </dcterms:creator>
  <dc:creator>Dustin Boswell 著</dc:creator>
  <dc:creator>角征典 訳</dc:creator>
  <dcterms:publisher>
    <foaf:Agent>
      <foaf:name>オライリー・ジャパン</foaf:name>
      <dcndl:location>東京</dcndl:location>
    </foaf:Agent>
  </dcterms:publisher>
  <dcterms:date>2012.6</dcterms:date>
  <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
  <dcterms:extent>237p ; 21cm</dcterms:extent>
  <dcndl:seriesTitle>THEORY/IN/PRACTICE</dcndl:seriesTitle>
  <dcterms:description>原タイトル: The Art of Readable Code</dcterms:description>
  <dcndl:originalLanguage rdf:datatype="http://purl.org/dc/terms/ISO639-2">eng</dcndl:originalLanguage>
</dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>"""


def _sru(body=READABLE_NDL):
    return (200, body)


def _openbd(summary, onix=None):
    rec = {"summary": summary}
    if onix is not None:
        rec["onix"] = onix
    return (200, json.dumps([rec]))


def _fetch(openbd, ndl=_sru(), calls=None):
    def fetch(url, params, timeout):
        if calls is not None:
            calls.append(url)
        if "openbd" in url:
            return openbd
        if "ndl" in url:
            return ndl
        return 404, ""
    return fetch


OBD_NO_ROLES = _openbd({
    "title": READABLE_TITLE,
    "author": "Boswell,Dustin 角,征典",
    "publisher": "オーム社",
    "pubdate": "201206",
    "series": "THEORY/IN/PRACTICE",
})


# --- 1. extra NDL request fills every missing field ---------------------------

def test_extra_ndl_fills_every_missing_field():
    calls = []
    b = lookup(ISBN, fetch=_fetch(OBD_NO_ROLES, calls=calls), retry=False)
    assert b.publisher == "オーム社"  # openBD kept
    assert b.title == READABLE_TITLE and b.subtitle == READABLE_SUB
    assert b.contributors[-1] == ("角, 征典", "translator")
    assert b.language == "ja"
    assert b.publisher_place == "東京"
    assert (b.extent, b.pages, b.size) == ("237p ; 21cm", 237, "21cm")
    assert (b.jpno, b.ndl_bibid) == ("22133671", "023737539")
    assert b.original_title == "The Art of Readable Code" and b.original_language == "en"
    assert b.title_reading.startswith("リーダブル")
    assert b.person_readings == [("角, 征典", "カド, マサノリ")]
    assert b.source == "openBD+NDL"
    assert len(calls) == 2 and "openbd" in calls[0] and "ndl" in calls[1]


def test_extra_ndl_does_not_overwrite_fields_openbd_already_filled():
    rec = _openbd(
        {"title": READABLE_TITLE, "author": "Boswell", "publisher": "オーム社", "pubdate": "201206"},
        {"DescriptiveDetail": {
            "Extent": [{"ExtentType": "11", "ExtentUnit": "03", "ExtentValue": "240"}],
            "Language": [{"LanguageRole": "01", "LanguageCode": "jpn"}],
        }},
    )
    b = lookup(ISBN, fetch=_fetch(rec), retry=False)
    assert b.pages == 240  # openBD, not NDL's 237
    assert b.language == "ja"  # already filled from openBD; NDL agrees
    assert b.publisher == "オーム社"
    assert b.extent == "237p ; 21cm"  # openBD left extent empty
    assert b.size == "21cm"
    assert b.source == "openBD+NDL"


def test_split_subtitle_false_still_clears_subtitle_after_ndl_fill():
    rec = _openbd({"title": "リーダブルコード", "author": "Boswell", "publisher": "オーム社"})
    on = lookup(ISBN, fetch=_fetch(rec), retry=False)
    # NDL subtitle does not belong to openBD's main-only title
    assert on.title == "リーダブルコード" and on.subtitle == ""
    assert on.language == "ja" and on.source == "openBD+NDL"
    off = lookup(ISBN, fetch=_fetch(OBD_NO_ROLES), retry=False, split_subtitle=False)
    assert off.subtitle == "" and off.title == READABLE_TITLE
    assert off.language == "ja" and off.publisher_place == "東京"


def test_ndl_not_asked_when_openbd_has_roles_and_no_translator():
    rec = _openbd(
        {"title": "女の氏名誕生", "author": "尾脇秀和", "publisher": "筑摩書房"},
        {"DescriptiveDetail": {
            "Contributor": [{"ContributorRole": ["A01"], "PersonName": {"content": "尾脇秀和"}}],
            "Language": [{"LanguageRole": "01", "LanguageCode": "jpn"}],
        }},
    )
    calls = []
    b = lookup("9784480076441", fetch=_fetch(rec, calls=calls), retry=False)
    assert b.language == "ja" and b.source == "openBD" and len(calls) == 1
    assert b.publisher_place == "" and b.jpno == ""


def test_order_without_ndl_does_not_fill_from_ndl():
    calls = []
    b = lookup(ISBN, fetch=_fetch(OBD_NO_ROLES, calls=calls), order=("openbd",), retry=False)
    assert b.language == "" and b.jpno == "" and b.source == "openBD"
    assert len(calls) == 1


def test_ndl_failure_keeps_openbd_fields():
    errs = []

    def fetch(url, params, timeout):
        if "openbd" in url:
            return OBD_NO_ROLES
        raise TimeoutError("ndl down")

    b = lookup(ISBN, fetch=fetch, on_error=lambda n, e: errs.append(n), retry=False)
    assert b.source == "openBD" and b.language == "" and b.contributors == []
    assert errs == ["ndl"]


def test_series_number_from_ndl_is_joined_onto_a_name_only_series():
    rec = _openbd({"title": "社会学の新地平", "author": "佐藤俊樹", "series": "岩波新書 新赤版"})
    ndl = _sru("""<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource>
  <dcterms:title>社会学の新地平</dcterms:title>
  <dcndl:seriesTitle>岩波新書 新赤版 ; 1994</dcndl:seriesTitle>
  <dc:creator>佐藤俊樹 著</dc:creator>
</dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>""")
    b = lookup("9784004319948", fetch=_fetch(rec, ndl), retry=False)
    assert b.series == "岩波新書 新赤版 ; 1994" and b.series_number == "1994"


# --- 2. language from openBD --------------------------------------------------

def test_openbd_language_role_01_and_02():
    rec = {
        "onix": {"DescriptiveDetail": {"Language": [
            {"LanguageRole": "01", "LanguageCode": "jpn", "CountryCode": "JP"},
            {"LanguageRole": "02", "LanguageCode": "eng"},
        ]}},
    }
    assert _openbd_languages(rec) == ("ja", "en")
    assert _openbd_languages({}) == ("", "")
    assert _openbd_languages({"onix": {"DescriptiveDetail": "odd"}}) == ("", "")
    # a single Language object, role 1, code in {"content": …}
    assert _openbd_languages({"onix": {"DescriptiveDetail": {
        "Language": {"LanguageRole": "1", "LanguageCode": {"content": "jpn"}},
    }}}) == ("ja", "")
    # missing role counts as 01; first usable code of each role wins
    assert _openbd_languages({"onix": {"DescriptiveDetail": {"Language": [
        {"LanguageCode": "xyz"},
        {"LanguageRole": "01", "LanguageCode": "eng"},
        {"LanguageRole": "01", "LanguageCode": "jpn"},
        {"LanguageRole": "02", "LanguageCode": "fre"},
    ]}}}) == ("en", "fr")
    # malformed / repeated entries: skip unusable codes and other roles
    assert _openbd_languages({"onix": {"DescriptiveDetail": {"Language": [
        None, "jpn", 3, {"LanguageRole": "03", "LanguageCode": "eng"},
        {"LanguageRole": "02", "LanguageCode": "xyz"},
        {"LanguageRole": "02", "LanguageCode": "fre"},
        {"LanguageRole": "02", "LanguageCode": "eng"},
    ]}}}) == ("ja", "fr")
    assert _openbd_languages({"onix": {"DescriptiveDetail": {"Language": [
        {"LanguageRole": 2, "LanguageCode": "eng"},
    ]}}}) == ("", "en")


def test_lookup_reads_openbd_language_without_asking_ndl():
    rec = _openbd(
        {"title": "女の氏名誕生", "author": "尾脇秀和"},
        {"DescriptiveDetail": {
            "Contributor": [{"ContributorRole": ["A01"], "PersonName": {"content": "尾脇秀和"}}],
            "Language": [
                {"LanguageRole": "01", "LanguageCode": "jpn"},
                {"LanguageRole": "02", "LanguageCode": "eng"},
            ],
        }},
    )
    calls = []
    b = lookup("9784480076441", fetch=_fetch(rec, calls=calls), retry=False)
    assert b.language == "ja" and b.original_language == "en"
    assert b.source == "openBD" and len(calls) == 1
    assert b.to_dict()["language"] == "ja" and b.to_dict()["original_language"] == "en"


def test_extra_ndl_fill_reads_fullwidth_extent():
    """Live NDL for 9784101010021 writes extent as ２２２ｐ ; １６ｃｍ (2026-12-22)."""
    rec = _openbd({"title": "倫敦塔・幻影の盾", "author": "夏目漱石", "publisher": "新潮社"})
    ndl = _sru("""<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource>
  <dcterms:title>倫敦塔</dcterms:title>
  <dc:creator>夏目漱石 著</dc:creator>
  <dcterms:language>jpn</dcterms:language>
  <dcterms:extent>２２２ｐ ; １６ｃｍ</dcterms:extent>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">123</dcterms:identifier>
</dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>""")
    b = lookup("9784101010021", fetch=_fetch(rec, ndl), retry=False)
    assert b.extent == "２２２ｐ ; １６ｃｍ"
    assert (b.pages, b.size) == (222, "16cm")
    assert b.language == "ja" and b.source == "openBD+NDL"
    d = b.to_dict()
    assert d["pages"] == 222 and d["size"] == "16cm" and d["language"] == "ja"
    assert to_csl(b)["number-of-pages"] == "222" and to_csl(b)["dimensions"] == "16cm"
    assert "pagetotal = {222}" in to_bibtex(b)
    assert "LA  - ja" in to_ris(b)
    table = _format_table([b])
    assert "JP:123" in table
    for fmt in ("bibtex", "csl"):
        back = loads(dumps(b, fmt), fmt)[0]
        assert back.pages == 222 and back.language == "ja"
        if fmt == "csl":
            assert back.size == "16cm"


def test_merge_and_split_subtitle_false_with_openbd_language():
    rec = _openbd(
        {"title": READABLE_TITLE, "author": "Boswell", "publisher": "オーム社"},
        {"DescriptiveDetail": {
            "Contributor": [{"ContributorRole": ["A01"], "PersonName": {"content": "Boswell"}}],
            "Language": [
                {"LanguageRole": "01", "LanguageCode": "jpn"},
                {"LanguageRole": "02", "LanguageCode": "eng"},
            ],
        }},
    )
    # roles without a translator: default lookup does not ask NDL
    calls = []
    dflt = lookup(ISBN, fetch=_fetch(rec, calls=calls), retry=False)
    assert dflt.language == "ja" and dflt.original_language == "en"
    assert dflt.source == "openBD" and len(calls) == 1
    assert dflt.subtitle == READABLE_SUB
    merged = lookup(ISBN, fetch=_fetch(rec), retry=False, merge=True)
    assert merged.language == "ja" and merged.original_language == "en"
    assert merged.original_title == "The Art of Readable Code"
    assert merged.extent == "237p ; 21cm" and merged.source == "openBD+NDL"
    off = lookup(ISBN, fetch=_fetch(rec), retry=False, merge=True, split_subtitle=False)
    assert off.subtitle == "" and off.title == READABLE_TITLE
    assert off.language == "ja" and off.pages == 237


def test_openbd_original_language_kept_when_ndl_fills_original_title():
    rec = _openbd(
        {"title": "ハリー・ポッターと賢者の石", "author": "J.K.ローリング"},
        {"DescriptiveDetail": {
            "Contributor": [
                {"ContributorRole": ["A01"], "PersonName": {"content": "J.K.ローリング"}},
                {"ContributorRole": ["B06"], "PersonName": {"content": "松岡佑子"}},
            ],
            "Language": [
                {"LanguageRole": "01", "LanguageCode": "jpn"},
                {"LanguageRole": "02", "LanguageCode": "eng"},
            ],
        }},
    )
    ndl = _sru("""<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dc:creator>J.K.ローリング 作</dc:creator>
  <dc:creator>松岡佑子 訳</dc:creator>
  <dcterms:description>原タイトル: Harry Potter and the philosopher's stone</dcterms:description>
  <dcndl:originalLanguage rdf:datatype="http://purl.org/dc/terms/ISO639-2">eng</dcndl:originalLanguage>
  <dcterms:language>jpn</dcterms:language>
</dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>""")
    b = lookup("9784915512377", fetch=_fetch(rec, ndl), retry=False)
    assert b.original_title.startswith("Harry Potter")
    assert b.original_language == "en" and b.language == "ja"
    assert b.source == "openBD+NDL"
