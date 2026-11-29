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


NDL_ROLES = (200, """<rss><item><title>ハリー・ポッターと賢者の石</title>
<description><![CDATA[<p>静山社,1999<p><ul><li>責任表示：J.K.ローリング 作,松岡佑子 訳</li></ul>]]></description>
<dc:creator>Rowling, J. K, 1965-</dc:creator>
<dc:creator>松岡, 佑子</dc:creator>
<dc:publisher>静山社</dc:publisher></item></rss>""")
NDL_MISMATCH = (200, """<rss><item><title>某書</title>
<description><![CDATA[<ul><li>責任表示：甲 監修、乙 編</li></ul>]]></description>
<dc:creator>乙</dc:creator><dc:publisher>某社</dc:publisher></item></rss>""")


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
