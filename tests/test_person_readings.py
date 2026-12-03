"""Readings kept per person (NDL foaf:Agent / openBD ONIX PersonName)."""
import json

from hondana import Book, dumps, loads, lookup, to_bibtex
from hondana.lookup import _book_from_dcndl, _sru_record_xml

# Trimmed from live NDL SRU records (2026-12-03): NDL reads the translator
# 松岡佑子 but not J.K. Rowling.
HP = """<dcndl:BibResource>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dcterms:creator><foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00765052">
    <foaf:name>Rowling, J. K, 1965-</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:creator><foaf:Agent rdf:about="http://id.ndl.go.jp/auth/entity/00732445">
    <foaf:name>松岡, 佑子</foaf:name><dcndl:transcription>マツオカ, ユウコ</dcndl:transcription></foaf:Agent></dcterms:creator>
  <dc:creator>J.K.ローリング 作</dc:creator>
  <dc:creator>松岡佑子 訳</dc:creator>
</dcndl:BibResource>"""

# A Japanese author, read by NDL, with a translator it does not read.
NEKO_EN = """<dcndl:BibResource>
  <dcterms:title>I am a cat</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>夏目, 漱石, 1867-1916</foaf:name>
    <dcndl:transcription>ナツメ, ソウセキ, 1867-1916</dcndl:transcription></foaf:Agent></dcterms:creator>
  <dcterms:creator><foaf:Agent><foaf:name>Turner, Aiko</foaf:name></foaf:Agent></dcterms:creator>
  <dc:creator>夏目漱石 著</dc:creator>
  <dc:creator>Aiko Turner 訳</dc:creator>
</dcndl:BibResource>"""


def _book(bib):
    return _book_from_dcndl(_sru_record_xml(
        "<searchRetrieveResponse><records><record><recordData>%s</recordData></record></records></searchRetrieveResponse>" % bib)[0])


def test_ndl_readings_are_tied_to_people():
    b = _book(HP)
    assert b.person_readings == [("松岡, 佑子", "マツオカ, ユウコ")]
    assert b.author_reading == "マツオカ, ユウコ"          # the plain list is unchanged
    assert b.reading_of("松岡, 佑子") == "マツオカ, ユウコ"
    assert b.reading_of("Rowling, J. K") == ""


def test_reading_of_ignores_spacing_and_forms():
    b = Book("", "x", person_readings=[("夏目, 漱石", "ナツメ, ソウセキ"), ("Rowling, J. K", "ローリング, J. K")])
    for name in ("夏目漱石", "夏目 漱石", "夏目，漱石", "夏目　漱石", "夏目, 漱石"):
        assert b.reading_of(name) == "ナツメ, ソウセキ"
    assert b.reading_of("Rowling J.K") == "ローリング, J. K"
    assert b.reading_of("") == "" and b.reading_of("誰か") == ""


def test_yomi_uses_the_author_reading_when_the_translator_has_none():
    b = _book(NEKO_EN)
    assert b.contributors == [("夏目, 漱石", "author"), ("Turner, Aiko", "translator")]
    assert b.person_readings == [("夏目, 漱石", "ナツメ, ソウセキ")]
    assert "yomi = {ナツメ, ソウセキ}" in to_bibtex(b, readings="yomi")
    assert "sortname = {ナツメ, ソウセキ}" in to_bibtex(b, readings="biblatex")
    # the same record with only the plain list (as 0.5.x kept it): a shorter list, left out
    old = Book(b.isbn, b.title, b.author, contributors=b.contributors, author_reading=b.author_reading)
    assert "yomi" not in to_bibtex(old, readings="yomi")


def test_a_translators_reading_is_never_the_authors():
    b = _book(HP)
    assert "yomi" not in to_bibtex(b, readings="yomi")    # Rowling has no reading
    assert "マツオカ" not in to_bibtex(b, readings="yomi")
    key = b.sort_key("author")
    assert "マツオカ" not in str(key)
    # sorted by the written name of the author, not by the translator's reading
    assert key[:2] == Book("", "x", author="Rowling, J. K").sort_key("author")[:2]


def test_sort_key_by_author_uses_the_first_authors_reading():
    nat = _book(NEKO_EN)
    other = Book("2", "別", author="芥川, 龍之介", author_reading="アクタガワ, リュウノスケ",
                 person_readings=[("芥川, 龍之介", "アクタガワ, リュウノスケ")])
    assert sorted([nat, other], key=lambda x: x.sort_key("author")) == [other, nat]
    # a translator listed first does not decide the order
    b = Book("3", "x", author="Turner, Aiko; 夏目, 漱石",
             contributors=[("Turner, Aiko", "translator"), ("夏目, 漱石", "author")],
             person_readings=[("夏目, 漱石", "ナツメ, ソウセキ")])
    assert b.sort_key("author")[:4] == Book("", "x", person_readings=[("夏目, 漱石", "ナツメ, ソウセキ")],
                                           author="夏目, 漱石").sort_key("author")[:4]


def test_all_authors_need_a_reading():
    b = Book("1", "x", author="夏目, 漱石; 森, 鷗外",
             contributors=[("夏目, 漱石", "author"), ("森, 鷗外", "author")],
             person_readings=[("夏目, 漱石", "ナツメ, ソウセキ")])
    assert "yomi" not in to_bibtex(b, readings="yomi")
    b.person_readings.append(("森, 鷗外", "モリ, オウガイ"))
    assert "yomi = {ナツメ, ソウセキ and モリ, オウガイ}" in to_bibtex(b, readings="yomi")


def test_book_with_only_editors_uses_their_readings():
    b = Book("1", "x", author="種村季弘／編集", contributors=[("種村, 季弘", "editor")],
             person_readings=[("種村, 季弘", "タネムラ, スエヒロ")])
    assert "yomi = {タネムラ, スエヒロ}" in to_bibtex(b, readings="yomi")


def test_without_person_readings_nothing_changes():
    b = Book("1", "x", author="夏目, 漱石", author_reading="ナツメ, ソウセキ")
    assert "yomi = {ナツメ, ソウセキ}" in to_bibtex(b, readings="yomi")
    assert b.sort_key("author")[:1] == Book("", "x", author="夏目, 漱石", author_reading="ナツメ, ソウセキ").sort_key("author")[:1]


def test_to_dict():
    assert _book(HP).to_dict()["person_readings"] == [{"name": "松岡, 佑子", "reading": "マツオカ, ユウコ"}]
    assert "person_readings" not in Book("1", "x").to_dict()


def test_bibtex_round_trip_ties_readings_back_to_people():
    b = _book(NEKO_EN)
    text = to_bibtex(b, readings="yomi")
    back = loads(text, "bibtex")[0]
    assert back.person_readings == [("夏目, 漱石", "ナツメ, ソウセキ")]
    assert back.reading_of("夏目漱石") == "ナツメ, ソウセキ"
    assert to_bibtex(back, readings="yomi") == text


def test_bibtex_round_trip_editor_only():
    b = Book("1", "x", author="種村季弘／編集", contributors=[("種村, 季弘", "editor")],
             person_readings=[("種村, 季弘", "タネムラ, スエヒロ")])
    text = to_bibtex(b, readings="biblatex")
    back = loads(text, "bibtex")[0]
    assert back.person_readings == [("種村, 季弘", "タネムラ, スエヒロ")]


def test_bibtex_readings_that_do_not_match_the_names_stay_unpaired():
    text = "@book{k,\n  author = {甲, 乙 and 丙, 丁},\n  yomi = {コウ, オツ}\n}\n"
    back = loads(text, "bibtex")[0]
    assert back.author_reading == "コウ, オツ" and back.person_readings == []


# --- openBD ---------------------------------------------------------------

OBD = (200, json.dumps([{
    "summary": {"title": "ハリー・ポッターと賢者の石", "author": "J.K.ローリング／著 松岡佑子／訳"},
    "onix": {"DescriptiveDetail": {"Contributor": [
        {"ContributorRole": ["A01"], "PersonName": {"content": "J.K.ローリング"}},
        {"ContributorRole": ["B06"], "PersonName": {"content": "松岡佑子", "collationkey": "マツオカ,ユウコ"}},
    ]}},
}]))


def test_openbd_readings_are_tied_to_people():
    b = lookup("9784915512377", fetch=lambda url, params, timeout: OBD if "openbd" in url else (404, ""),
               order=("openbd",))
    assert b.person_readings == [("松岡佑子", "マツオカ, ユウコ")]
    assert b.author_reading == "マツオカ, ユウコ"
    assert b.reading_of("松岡, 佑子") == "マツオカ, ユウコ"
    assert b.contributors == [("J.K.ローリング", "author"), ("松岡佑子", "translator")]


def test_merge_keeps_the_first_sources_pairs():
    sru = "<searchRetrieveResponse><records><record><recordData>%s</recordData></record></records></searchRetrieveResponse>" % HP

    def fetch(url, params, timeout):
        return OBD if "openbd" in url else (200, sru) if "ndlsearch" in url else (404, "")
    b = lookup("9784915512377", fetch=fetch, order=("openbd", "ndl"), merge=True)
    assert b.person_readings == [("松岡佑子", "マツオカ, ユウコ")]
