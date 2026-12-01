"""Readings from the sources (no guessing) and 五十音順 sort keys."""
import json

import pytest

from hondana import Book, lookup
from hondana.fold import gojuon_key


def _only(host, resp):
    return lambda url, params, timeout: resp if host in url else (404, "")


OPENBD = [{
    "summary": {"title": "ハリー・ポッターと賢者の石", "author": "Rowling,J.K,1965- 松岡,佑子"},
    "onix": {"DescriptiveDetail": {
        "TitleDetail": {"TitleType": "01", "TitleElement": {"TitleElementLevel": "01", "TitleText": {
            "collationkey": "ハリー ポッター ト ケンジャ ノ イシ", "content": "ハリー・ポッターと賢者の石"}}},
        "Contributor": [
            {"ContributorRole": [], "PersonName": {"content": "Rowling, J. K, 1965-", "collationkey": ""}},
            {"ContributorRole": [], "PersonName": {"content": "松岡, 佑子", "collationkey": "マツオカ, ユウコ"}},
        ]}},
}]
def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


NDL = _sru("""<dcndl:BibResource>
  <dcterms:title>吾輩は猫である</dcterms:title>
  <dc:title><rdf:Description>
    <rdf:value>吾輩は猫である</rdf:value>
    <dcndl:transcription>ワガハイ ワ ネコ デ アル</dcndl:transcription>
  </rdf:Description></dc:title>
  <dcterms:creator><foaf:Agent>
    <foaf:name>夏目, 漱石, 1867-1916</foaf:name>
    <dcndl:transcription>ナツメ, ソウセキ, 1867-1916</dcndl:transcription>
  </foaf:Agent></dcterms:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>岩波書店</foaf:name></foaf:Agent></dcterms:publisher>
</dcndl:BibResource>""")


def test_openbd_readings():
    b = lookup("9784915512377", fetch=_only("openbd", (200, json.dumps(OPENBD))), order=("openbd",))
    assert b.title_reading == "ハリー ポッター ト ケンジャ ノ イシ"
    assert b.author_reading == "マツオカ, ユウコ"   # Rowling has no reading


def test_ndl_readings_drop_life_dates():
    b = lookup("9784003101018", fetch=_only("ndl", NDL), order=("ndl",))
    assert b.title_reading == "ワガハイ ワ ネコ デ アル"
    assert b.author_reading == "ナツメ, ソウセキ"
    assert b.to_dict()["title_reading"] == "ワガハイ ワ ネコ デ アル"


def test_no_reading_no_key():
    assert "title_reading" not in Book(isbn="1", title="x").to_dict()


def test_gojuon_key_dictionary_order():
    words = ["きつね", "ガム", "カード", "かめ", "がっこう", "かっぱ"]
    assert sorted(words, key=gojuon_key) == ["カード", "がっこう", "かっぱ", "ガム", "かめ", "きつね"]


def test_gojuon_key_voiced_mark_breaks_ties_only():
    assert gojuon_key("はし") < gojuon_key("ばし") < gojuon_key("はしご")


def test_gojuon_key_groups():
    keys = sorted(["漢字", "abc", "あいう"], key=gojuon_key)
    assert keys == ["あいう", "abc", "漢字"]


def test_sort_key_by_title_uses_reading():
    books = [
        Book("1", "吾輩は猫である", title_reading="ワガハイ ワ ネコ デ アル"),
        Book("2", "坊っちゃん", title_reading="ボッチャン"),
        Book("3", "こころ"),
        Book("4", "三四郎", title_reading="サンシロウ"),
    ]
    assert [b.title for b in sorted(books, key=Book.sort_key)] == ["こころ", "三四郎", "坊っちゃん", "吾輩は猫である"]


def test_sort_key_by_author():
    a = Book("1", "B", author="夏目, 漱石", author_reading="ナツメ, ソウセキ")
    b = Book("2", "A", author="芥川, 龍之介", author_reading="アクタガワ, リュウノスケ")
    assert sorted([a, b], key=lambda x: x.sort_key("author")) == [b, a]


def test_sort_key_ignores_partial_author_readings():
    # NDL read only the translator: the first person's key must not be マツオカ.
    b = Book("1", "x", author="Rowling, J. K; 松岡, 佑子", author_reading="マツオカ, ユウコ")
    assert b.sort_key("author")[1] == gojuon_key("Rowling, J. K")[1]


def test_sort_key_bad_by():
    with pytest.raises(ValueError):
        Book("1", "x").sort_key("year")
