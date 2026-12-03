"""Contributor roles (著 / 訳 / 編 / 監修 / 絵) in sources, exports and read-back."""
import json

import pytest

from hondana import Book, dumps, loads, lookup, to_bibtex, to_csl, to_ris
from hondana.export import people, split_authors
from hondana.names import parse_contributors, role_of


@pytest.mark.parametrize("text, expected", [
    ("J.K.ローリング 作、松岡佑子 訳", [("J.K.ローリング", "author"), ("松岡佑子", "translator")]),
    ("Dustin Boswell/Trevor Foucher 著、角征典 訳",
     [("Dustin Boswell", "author"), ("Trevor Foucher", "author"), ("角征典", "translator")]),
    ("山田太郎 編 ; 鈴木花子 訳", [("山田太郎", "editor"), ("鈴木花子", "translator")]),
    ("甲 監修、乙 絵、丙 文", [("甲", "supervisor"), ("乙", "illustrator"), ("丙", "author")]),
    ("夏目漱石／著", [("夏目漱石", "author")]),
    ("尾田栄一郎∥著", [("尾田栄一郎", "author")]),
    ("夏目,漱石,1867-1916", [("夏目, 漱石", "author")]),
    ("山田耕作", [("山田耕作", "author")]),
])
def test_parse_contributors(text, expected):
    assert [(str(c.name), c.role) for c in parse_contributors(text)] == expected


def test_role_of():
    assert role_of("訳") == "translator"
    assert role_of("[監修]") == "supervisor"
    assert role_of("編著") == "editor"
    assert role_of("??") == "author"


def test_split_authors_leaves_out_translators():
    assert split_authors("J.K.ローリング 作、松岡佑子 訳") == ["J.K.ローリング"]


ROLES = Book(
    isbn="9784915512377", title="ハリー・ポッターと賢者の石", author="Rowling, J. K; 松岡, 佑子",
    publisher="静山社", year="1999",
    contributors=[("Rowling, J. K", "author"), ("松岡, 佑子", "translator"),
                  ("某, 編者", "editor"), ("某, 監修者", "supervisor"), ("某, 画家", "illustrator")],
)


def test_people_prefers_contributors():
    who = people(ROLES)
    assert [str(n) for n in who["author"]] == ["Rowling, J. K"]
    assert [str(n) for n in who["translator"]] == ["松岡, 佑子"]


def test_bibtex_roles():
    text = to_bibtex(ROLES)
    assert "author = {Rowling, J. K}" in text
    assert "translator = {松岡, 佑子}" in text
    assert "editor = {某, 編者}" in text
    assert "illustrator = {某, 画家}" in text
    assert "editora = {某, 監修者}" in text and "editoratype = {collaborator}" in text
    assert "松岡" not in text.split("translator")[0]  # not an author


def test_ris_roles():
    lines = to_ris(ROLES).splitlines()
    assert "AU  - Rowling, J. K" in lines
    assert "A4  - 松岡, 佑子" in lines
    assert "A2  - 某, 編者" in lines
    assert not any(l.startswith("AU  - 松岡") for l in lines)


def test_csl_roles():
    item = to_csl(ROLES)
    assert item["author"] == [{"family": "Rowling", "given": "J. K"}]
    assert item["translator"] == [{"family": "松岡", "given": "佑子"}]
    assert item["editor"] == [{"family": "某", "given": "編者"}]
    assert item["illustrator"] == [{"family": "某", "given": "画家"}]
    assert item["editorial-director"] == [{"family": "某", "given": "監修者"}]


def test_roles_from_author_string_without_contributors():
    b = Book(isbn="9784873115658", title="リーダブルコード",
             author="Dustin Boswell/Trevor Foucher 著、角征典 訳")
    assert "translator = {角征典}" in to_bibtex(b)
    assert to_csl(b)["author"] == [{"literal": "Dustin Boswell"}, {"literal": "Trevor Foucher"}]


@pytest.mark.parametrize("fmt", ["bibtex", "ris", "csl"])
def test_roles_round_trip(fmt):
    text = dumps(ROLES, fmt)
    back = loads(text, fmt)[0]
    assert dumps(back, fmt) == text
    assert ("松岡, 佑子", "translator") in back.contributors
    assert back.author == "Rowling, J. K"


def test_plain_file_reads_back_without_contributors():
    back = loads(dumps(Book(isbn="9784003101018", title="吾輩は猫である", author="夏目漱石"), "bibtex"))[0]
    assert back.contributors == []


def test_to_dict_contributors():
    d = ROLES.to_dict()
    assert d["contributors"][1] == {"name": "松岡, 佑子", "role": "translator"}
    assert "contributors" not in Book(isbn="1", title="x").to_dict()


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


NDL_ROLES = _sru("""<dcndl:BibResource>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>Rowling, J. K, 1965-</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:creator><foaf:Agent><foaf:name>松岡, 佑子</foaf:name></foaf:Agent></dcterms:creator>
  <dc:creator>J.K.ローリング 作,松岡佑子 訳</dc:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>静山社</foaf:name></foaf:Agent></dcterms:publisher>
</dcndl:BibResource>""")
NDL_MISMATCH = _sru("""<dcndl:BibResource>
  <dcterms:title>某書</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>乙</foaf:name></foaf:Agent></dcterms:creator>
  <dc:creator>甲 監修、乙 編</dc:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>某社</foaf:name></foaf:Agent></dcterms:publisher>
</dcndl:BibResource>""")


def _only(host, resp):
    return lambda url, params, timeout: resp if host in url else (404, "")


def test_ndl_roles_keep_authority_names():
    b = lookup("9784915512377", fetch=_only("ndl", NDL_ROLES), order=("ndl",))
    assert b.contributors == [("Rowling, J. K", "author"), ("松岡, 佑子", "translator")]
    assert "translator = {松岡, 佑子}" in to_bibtex(b)


def test_ndl_roles_when_counts_differ_use_statement():
    b = lookup("9784915512377", fetch=_only("ndl", NDL_MISMATCH), order=("ndl",))
    assert b.contributors == [("甲", "supervisor"), ("乙", "editor")]


def test_openbd_onix_roles():
    payload = [{"summary": {"title": "某書", "author": "甲 乙"},
                "onix": {"DescriptiveDetail": {"Contributor": [
                    {"ContributorRole": ["A01"], "PersonName": {"content": "甲"}},
                    {"ContributorRole": ["B06"], "PersonName": {"content": "乙"}},
                    {"ContributorRole": ["B20"], "PersonName": {"content": "丙"}},
                ]}}}]
    b = lookup("9784915512377", fetch=_only("openbd", (200, json.dumps(payload))), order=("openbd",))
    assert b.contributors == [("甲", "author"), ("乙", "translator"), ("丙", "supervisor")]


def test_openbd_empty_roles_leave_contributors_empty():
    payload = [{"summary": {"title": "某書", "author": "夏目,漱石"},
                "onix": {"DescriptiveDetail": {"Contributor": [
                    {"ContributorRole": [], "PersonName": {"content": "夏目, 漱石"}}]}}}]
    b = lookup("9784915512377", fetch=_only("openbd", (200, json.dumps(payload))), order=("openbd",))
    assert b.contributors == []


# --- default lookup fills roles from NDL when the first source has none -----

READABLE_ISBN = "9784873115658"
READABLE_OBD = (200, json.dumps([{"summary": {
    "title": "リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック",
    "author": "Boswell,Dustin Foucher,Trevor 角,征典",
    "publisher": "オーム社",
    "pubdate": "201206",
    "series": "THEORY/IN/PRACTICE",
}}]))
READABLE_NDL = _sru("""<dcndl:BibResource>
  <dcterms:title>リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>Boswell, Dustin</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:creator><foaf:Agent><foaf:name>Foucher, Trevor</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:creator><foaf:Agent><foaf:name>角, 征典</foaf:name></foaf:Agent></dcterms:creator>
  <dc:creator>Dustin Boswell, Trevor Foucher 著,角征典 訳</dc:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>オライリー・ジャパン</foaf:name></foaf:Agent></dcterms:publisher>
</dcndl:BibResource>""")


def _log(host_map, calls=None):
    def fetch(url, params, timeout):
        if calls is not None:
            calls.append(url)
        for host, resp in host_map.items():
            if host in url:
                if isinstance(resp, Exception):
                    raise resp
                return resp
        return 404, ""
    return fetch


def test_default_lookup_fills_translator_from_ndl():
    """リーダブルコード: openBD has no roles; default lookup still gets 角征典 as translator."""
    calls = []
    b = lookup(READABLE_ISBN, fetch=_log({"openbd": READABLE_OBD, "ndl": READABLE_NDL}, calls))
    assert b.publisher == "オーム社"  # still openBD; not NDL's オライリー・ジャパン
    assert b.contributors == [
        ("Boswell, Dustin", "author"),
        ("Foucher, Trevor", "author"),
        ("角, 征典", "translator"),
    ]
    assert b.source == "openBD+NDL"
    assert "translator = {角, 征典}" in to_bibtex(b)
    assert "author = {Boswell, Dustin and Foucher, Trevor}" in to_bibtex(b)
    assert to_csl(b)["translator"] == [{"family": "角", "given": "征典"}]
    assert len(calls) == 2 and "openbd" in calls[0] and "ndl" in calls[1]


def test_ndl_not_asked_when_openbd_already_has_roles():
    """Roles present and no translator (so no original title to look for): one request."""
    payload = [{"summary": {"title": "某書", "author": "甲 乙"},
                "onix": {"DescriptiveDetail": {"Contributor": [
                    {"ContributorRole": ["A01"], "PersonName": {"content": "甲"}},
                    {"ContributorRole": ["A12"], "PersonName": {"content": "乙"}},
                ]}}}]
    calls = []
    b = lookup(READABLE_ISBN, fetch=_log({"openbd": (200, json.dumps(payload)), "ndl": READABLE_NDL}, calls))
    assert b.contributors == [("甲", "author"), ("乙", "illustrator")]
    assert b.source == "openBD" and len(calls) == 1


def test_ndl_failure_keeps_openbd_result():
    calls, errs = [], []
    b = lookup(
        READABLE_ISBN,
        fetch=_log({"openbd": READABLE_OBD, "ndl": TimeoutError("x")}, calls),
        on_error=lambda n, e: errs.append(n),
    )
    assert b.source == "openBD" and b.contributors == [] and b.publisher == "オーム社"
    assert errs == ["ndl"] and len(calls) == 2

    b = lookup(READABLE_ISBN, fetch=_log({"openbd": READABLE_OBD}))  # NDL 404
    assert b.source == "openBD" and b.contributors == []


def test_ndl_without_roles_does_not_change_source():
    ndl = _sru("<dcndl:BibResource><dcterms:title>x</dcterms:title><dcterms:creator><foaf:Agent><foaf:name>某</foaf:name></foaf:Agent></dcterms:creator></dcndl:BibResource>")
    b = lookup(READABLE_ISBN, fetch=_log({"openbd": READABLE_OBD, "ndl": ndl}))
    assert b.source == "openBD" and b.contributors == []


def test_order_without_ndl_skips_the_extra_request():
    calls = []
    b = lookup(READABLE_ISBN, fetch=_log({"openbd": READABLE_OBD, "ndl": READABLE_NDL}, calls),
               order=("openbd",))
    assert b.source == "openBD" and b.contributors == [] and len(calls) == 1


# Real SRU records carry one dc:creator per statement (checked live for
# 9784915512377 and 9784873115658 on 2026-12-03), not one joined string.
NDL_SPLIT_STATEMENT = _sru("""<dcndl:BibResource>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dcterms:creator><foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00765052">
    <foaf:name>Rowling, J. K, 1965-</foaf:name>
  </foaf:Agent></dcterms:creator>
  <dcterms:creator><foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00732445">
    <foaf:name>松岡, 佑子</foaf:name>
    <dcndl:transcription>マツオカ, ユウコ</dcndl:transcription>
  </foaf:Agent></dcterms:creator>
  <dc:creator>J.K.ローリング 作</dc:creator>
  <dc:creator>松岡佑子 訳</dc:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>静山社</foaf:name></foaf:Agent></dcterms:publisher>
</dcndl:BibResource>""")


def test_ndl_sru_statement_in_several_dc_creator_elements():
    b = lookup("9784915512377", fetch=_only("ndl", NDL_SPLIT_STATEMENT), order=("ndl",))
    assert b.contributors == [("Rowling, J. K", "author"), ("松岡, 佑子", "translator")]
    text = to_bibtex(b)
    assert "author = {Rowling, J. K}" in text
    assert "translator = {松岡, 佑子}" in text


def test_ndl_sru_statement_only_dc_creator_elements():
    xml = NDL_SPLIT_STATEMENT[1].replace(
        NDL_SPLIT_STATEMENT[1][NDL_SPLIT_STATEMENT[1].index("<dcterms:creator>"):NDL_SPLIT_STATEMENT[1].index("<dc:creator>")], "")
    b = lookup("9784915512377", fetch=_only("ndl", (200, xml)), order=("ndl",))
    assert b.author == "J.K.ローリング 作、松岡佑子 訳"
    assert b.contributors == [("J.K.ローリング", "author"), ("松岡佑子", "translator")]
