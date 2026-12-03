"""Opt-in kana readings in BibTeX (pBibTeX yomi / biblatex sortname)."""
import pytest

from hondana import Book, dumps, loads, to_bibtex
from hondana.__main__ import main


NEKO = Book(
    isbn="9784101010014",
    title="吾輩は猫である",
    author="夏目, 漱石",
    publisher="新潮社",
    year="2003",
    title_reading="ワガハイ ワ ネコ デ アル",
    author_reading="ナツメ, ソウセキ",
)


def test_default_bibtex_has_no_reading_fields():
    text = to_bibtex(NEKO)
    assert "yomi" not in text and "sortname" not in text and "sorttitle" not in text
    assert to_bibtex(NEKO, readings="") == text
    assert NEKO.to_bibtex() == text
    assert dumps(NEKO, "bibtex") == text


def test_yomi_is_author_reading():
    text = to_bibtex(NEKO, readings="yomi")
    assert "yomi = {ナツメ, ソウセキ}" in text
    assert "sortname" not in text and "sorttitle" not in text
    assert "yomi" not in to_bibtex(NEKO)  # default still clean


def test_biblatex_sortname_and_sorttitle():
    text = to_bibtex(NEKO, readings="biblatex")
    assert "sortname = {ナツメ, ソウセキ}" in text
    assert "sorttitle = {ワガハイ ワ ネコ デ アル}" in text
    assert "yomi" not in text


def test_several_author_readings_use_and():
    b = Book(isbn="1", title="x", author_reading="ナツメ, ソウセキ; マツオカ, ユウコ")
    assert "yomi = {ナツメ, ソウセキ and マツオカ, ユウコ}" in to_bibtex(b, readings="yomi")


def test_missing_readings_omitted():
    plain = Book(isbn="9784101010014", title="吾輩は猫である")
    assert "yomi" not in to_bibtex(plain, readings="yomi")
    assert "sortname" not in to_bibtex(plain, readings="biblatex")
    only_title = Book(isbn="1", title="x", title_reading="ワガハイ")
    assert "yomi" not in to_bibtex(only_title, readings="yomi")
    text = to_bibtex(only_title, readings="biblatex")
    assert "sorttitle = {ワガハイ}" in text and "sortname" not in text


def test_unknown_readings_rejected():
    with pytest.raises(ValueError, match="readings"):
        to_bibtex(NEKO, readings="romaji")
    with pytest.raises(ValueError, match="bibtex"):
        dumps(NEKO, "ris", readings="yomi")


def test_loads_reads_yomi_and_sort_fields():
    yomi = loads(to_bibtex(NEKO, readings="yomi"), "bibtex")[0]
    assert yomi.author_reading == "ナツメ, ソウセキ"
    assert yomi.title_reading == ""  # yomi is authors only
    back = loads(to_bibtex(NEKO, readings="biblatex"), "bibtex")[0]
    assert back.author_reading == "ナツメ, ソウセキ"
    assert back.title_reading == "ワガハイ ワ ネコ デ アル"
    # writing again with the same flag is a stable round trip
    assert dumps(back, "bibtex", readings="biblatex") == to_bibtex(NEKO, readings="biblatex")


def test_cli_lookup_readings(monkeypatch, capsys):
    monkeypatch.setattr(
        "hondana.__main__.lookup_many",
        lambda *a, **k: [NEKO],
    )
    assert main(["lookup", "9784101010014", "--format", "bibtex", "--readings", "yomi"]) == 0
    assert "yomi = {ナツメ, ソウセキ}" in capsys.readouterr().out


def test_cli_convert_readings_not_for_json(tmp_path, capsys):
    bib = tmp_path / "a.bib"
    bib.write_text(to_bibtex(NEKO), encoding="utf-8")
    assert main(["convert", str(bib), "--to", "json", "--readings", "yomi"]) == 1
    assert "--readings" in capsys.readouterr().err


def test_partial_author_readings_are_not_written():
    # openBD / NDL read the translator but not Rowling: the one reading
    # would make jplain sort Rowling under マ.
    b = Book(isbn="9784915512377", title="ハリー・ポッターと賢者の石",
             author="Rowling, J. K, 1965-; 松岡, 佑子", author_reading="マツオカ, ユウコ",
             title_reading="ハリー ポッター ト ケンジャ ノ イシ")
    assert "yomi" not in to_bibtex(b, readings="yomi")
    text = to_bibtex(b, readings="biblatex")
    assert "sortname" not in text
    assert "sorttitle = {ハリー ポッター ト ケンジャ ノ イシ}" in text


def test_readings_of_translators_are_left_out():
    b = Book(isbn="1", title="x", author="Rowling, J. K; 松岡, 佑子",
             author_reading="ローリング, J. K; マツオカ, ユウコ",
             contributors=[("Rowling, J. K", "author"), ("松岡, 佑子", "translator")])
    assert "yomi = {ローリング, J. K}" in to_bibtex(b, readings="yomi")
    # role words in the author string work the same without contributors
    c = Book(isbn="1", title="x", author="ローリング 作; 松岡佑子 訳",
             author_reading="ローリング; マツオカ, ユウコ")
    assert "yomi = {ローリング}" in to_bibtex(c, readings="yomi")


def test_editor_only_book_keeps_editor_reading():
    b = Book(isbn="1", title="x", author="種村季弘／編集", author_reading="タネムラ, スエヒロ")
    assert "yomi = {タネムラ, スエヒロ}" in to_bibtex(b, readings="yomi")
