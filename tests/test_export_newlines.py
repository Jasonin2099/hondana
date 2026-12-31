"""RIS values must stay on one line; BibTeX/CSL keep special characters."""
import json

from hondana import Book, dumps, loads, to_bibtex, to_csl, to_ris
from hondana.export import RIS_LICENCE_PREFIX


NEWLINE = Book(
    isbn="9784003101018",
    title="吾輩は猫である\nワガハイ ワ ネコ デ アル",
    author="夏目漱石\nナツメ ソウセキ",
    publisher="岩波書店\n東京",
    publisher_place="東京\n千代田",
    year="1990",
    series="岩波文庫\n緑",
    volume="上\n巻",
    edition="改版\n2",
    language="ja",
    description="紹介\n文",
    licence="cc-by",
    attribution="出典：A\n出典：B",
)


def test_to_ris_newlines_do_not_break_the_record():
    text = to_ris(NEWLINE)
    body = [line for line in text.splitlines() if line]
    # Every non-empty line is a RIS tag; leftover title/author lines would not match.
    assert all(len(line) >= 6 and line[2:6] == "  - " for line in body)
    assert "TI  - 吾輩は猫である ワガハイ ワ ネコ デ アル" in body
    assert "AU  - 夏目漱石 ナツメ ソウセキ" in body
    assert "PB  - 岩波書店 東京" in body
    assert "T2  - 岩波文庫 緑" in body
    assert "AB  - 紹介 文" in body
    assert "N1  - 出典：A" in body and "N1  - 出典：B" in body
    assert f"N1  - {RIS_LICENCE_PREFIX}cc-by" in body
    back = loads(text)
    assert len(back) == 1
    assert back[0].title == "吾輩は猫である ワガハイ ワ ネコ デ アル"
    assert back[0].author == "夏目漱石 ナツメ ソウセキ"


def test_to_ris_crlf_in_title():
    text = to_ris(Book(isbn="", title="A\r\nB", year="2000"))
    assert "TI  - A B" in text.splitlines()
    assert loads(text)[0].title == "A B"


def test_bibtex_and_csl_keep_specials_and_escape_latex():
    b = Book(
        isbn="9784003101018",
        title=r"Costs $50 & 100% {off}_now ~x ^y \z",
        author="夏目漱石",
        publisher="岩波書店",
        year="1990",
        licence="cc-by",
        attribution="出典：X_Y & 100%",
    )
    bib = to_bibtex(b)
    assert r"Costs \$50 \& 100\% \{off\}\_now \textasciitilde{}x \textasciicircum{}y \textbackslash{}z" in bib
    assert r"note = {出典：X\_Y \& 100\%}" in bib
    assert loads(bib)[0].title == r"Costs $50 & 100% {off}_now ~x ^y \z"
    item = to_csl(b)
    assert item["title"] == r"Costs $50 & 100% {off}_now ~x ^y \z"
    assert item["note"] == "出典：X_Y & 100%"
    payload = json.loads(dumps(b, "csl"))
    assert payload["title"] == item["title"]
    # Control characters stay JSON-legal.
    weird = Book(isbn="", title="a\nb\tc", year="2001")
    parsed = json.loads(dumps(weird, "csl"))
    assert parsed["title"] == "a\nb\tc"
