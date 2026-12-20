"""Batch 11: openBD format / description / toc, and entry types read back by loads()."""
import json
from pathlib import Path

import pytest

from hondana import Book, dumps, loads, lookup, to_bibtex, to_csl, to_ris
from hondana.lookup import _openbd, _openbd_format, _openbd_text

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "openbd_batch11.json").read_text(encoding="utf-8"))
BY_ISBN = {r["summary"]["isbn"]: r for r in FIXTURE}


def _openbd_only(rec):
    def fetch(url, params, timeout):
        if "api.openbd.jp" in url:
            return 200, json.dumps([rec])
        return 404, ""
    return fetch


def _book_from(isbn):
    return _openbd(isbn, _openbd_only(BY_ISBN[isbn]))


# --- 1. format (判型) ---------------------------------------------------------

def test_openbd_format_from_live_fixture():
    assert _book_from("9784480076441").format == "新書"      # ONIX ProductFormDetail B112
    assert _book_from("9784065136225").format == "A5"        # B108
    # no ONIX code: hanmoto.hankeidokuji as written
    assert _book_from("9784004319948").format == "新書判"


@pytest.mark.parametrize("code,label", [
    ("B108", "A5"), ("B109", "B5"), ("B110", "B6"), ("B111", "文庫"), ("B112", "新書"),
    ("B119", "四六判"), ("B120", "四六判変形"), ("B121", "A4"), ("B128", "菊判"), ("B134", "A5"),
    ("b112", "新書"),
    ("B102", "B102"),  # no Japanese format name: the code is kept
])
def test_openbd_format_codes(code, label):
    assert _openbd_format({"onix": {"DescriptiveDetail": {"ProductFormDetail": code}}}) == label


def test_openbd_format_list_and_odd_shapes():
    assert _openbd_format({"onix": {"DescriptiveDetail": {"ProductFormDetail": ["B111", "B102"]}}}) == "文庫"
    assert _openbd_format({"onix": {"DescriptiveDetail": "odd"}, "hanmoto": {"hankeidokuji": " 四六判 "}}) == "四六判"
    assert _openbd_format({}) == ""
    assert _openbd_format({"onix": {"DescriptiveDetail": {"ProductFormDetail": ""}}}) == ""


def test_format_is_not_size_and_is_in_json():
    b = _book_from("9784480076441")
    assert b.size == ""
    assert b.to_dict()["format"] == "新書"
    assert "format" not in Book(isbn="", title="x").to_dict()
    # citation formats have no field for it
    assert "新書" not in to_bibtex(b).replace("ちくま新書", "")


def test_merge_fills_format_description_toc():
    rec = BY_ISBN["9784480076441"]

    def fetch(url, params, timeout):
        if "api.openbd.jp" in url:
            return 200, json.dumps([rec])
        return 404, ""
    b = lookup("9784480076441", fetch=fetch, order=("openbd", "google"), merge=True)
    assert b.format == "新書" and b.description and b.toc


# --- 2. description and toc ---------------------------------------------------

def test_openbd_description_prefers_text_type_03_for_all_audiences():
    b = _book_from("9784480076441")
    tc = BY_ISBN["9784480076441"]["onix"]["CollateralDetail"]["TextContent"]
    want = [t for t in tc if t["TextType"] == "03"][0]["Text"].strip()
    assert b.description == want
    toc = [t for t in tc if t["TextType"] == "04"][0]["Text"].strip()
    assert b.toc == toc and "\n" in b.toc
    d = b.to_dict()
    assert d["description"] == want and d["toc"] == toc


def test_openbd_without_texts():
    b = _book_from("9784065136225")
    assert b.description == "" and b.toc == ""
    assert "description" not in b.to_dict() and "toc" not in b.to_dict()


def test_description_falls_back_to_short_description():
    texts = [
        {"TextType": "02", "ContentAudience": "04", "Text": "limited short"},
        {"TextType": "02", "ContentAudience": "00", "Text": "short"},
    ]
    rec = {"onix": {"CollateralDetail": {"TextContent": texts}}}
    assert _openbd_text(rec, ("03", "02")) == "short"
    assert _openbd_text({"onix": {"CollateralDetail": {"TextContent": texts[:1]}}}, ("03", "02")) == "limited short"
    assert _openbd_text({"onix": {"CollateralDetail": {"TextContent": {"TextType": "3", "Text": {"content": "dict"}}}}}, ("03",)) == "dict"
    assert _openbd_text({"onix": {"CollateralDetail": "odd"}}, ("03",)) == ""


def test_description_exported_as_abstract_toc_not():
    b = _book_from("9784480076441")
    bib = to_bibtex(b)
    assert "abstract = {" + b.description + "}" in bib
    assert b.toc.split("\n")[0] not in bib
    assert to_csl(b)["abstract"] == b.description
    assert "toc" not in to_csl(b)
    ris = to_ris(b)
    assert "AB  - " + " ".join(b.description.split()) in ris
    assert b.toc.split("\n")[0] not in ris


@pytest.mark.parametrize("fmt", ["bibtex", "ris", "csl"])
def test_abstract_read_back(fmt):
    b = Book(isbn="9784003101018", title="吾輩は猫である", description="猫の話。")
    back = loads(dumps(b, fmt))[0]
    assert back.description == "猫の話。"
    assert dumps(back, fmt) == dumps(b, fmt)


def test_ris_abstract_is_one_line_and_n2_is_read():
    b = Book(isbn="", title="x", description="一行目\n二行目")
    ris = to_ris(b)
    assert "AB  - 一行目 二行目" in ris
    assert loads(ris)[0].description == "一行目 二行目"
    assert loads("TY  - BOOK\nTI  - x\nN2  - 要約\nER  - \n")[0].description == "要約"


def test_multiline_description_round_trip():
    b = Book(isbn="9784003101018", title="吾輩は猫である", description="一行目\n\n二行目")
    bib = dumps(b, "bibtex")
    assert "abstract = {一行目\n\n二行目}" in bib
    assert loads(bib)[0].description == "一行目\n\n二行目"
    assert dumps(loads(bib)[0], "bibtex") == bib
    assert loads(dumps(b, "csl"))[0].description == "一行目\n\n二行目"
    # a wrapped title still collapses, as before
    wrapped = "@book{k,\n  title = {A long\n    title},\n  abstract = {keep\nthis}\n}\n"
    back = loads(wrapped)[0]
    assert back.title == "A long title" and back.description == "keep\nthis"


def test_openbd_text_list_keeps_line_breaks():
    rec = {"onix": {"CollateralDetail": {"TextContent": [
        {"TextType": "04", "ContentAudience": "00", "Text": ["第一章", "第二章"]},
    ]}}}
    assert _openbd_text(rec, ("04",)) == "第一章\n第二章"


def test_book_without_description_exports_as_before():
    b = Book(isbn="9784003101018", title="吾輩は猫である")
    assert "abstract" not in to_bibtex(b) and "AB  -" not in to_ris(b) and "abstract" not in to_csl(b)


# --- 3. entry type and journal ------------------------------------------------

ARTICLE_BIB = """@article{yamada2020,
  title = {題名},
  author = {山田, 太郎},
  journal = {文学},
  year = {2020},
  number = {3},
  volume = {12}
}

@book{neko,
  title = {吾輩は猫である}
}
"""

ARTICLE_RIS = """TY  - JOUR
TI  - 題名
AU  - 山田, 太郎
T2  - 文学
VL  - 12
PY  - 2020
ER  - 

TY  - BOOK
TI  - 吾輩は猫である
T2  - 岩波文庫
ER  - 
"""

ARTICLE_CSL = json.dumps([
    {"id": "yamada2020", "type": "article-journal", "title": "題名",
     "author": [{"literal": "山田, 太郎"}], "container-title": "文学", "volume": "12",
     "issued": {"date-parts": [[2020]]}},
    {"id": "neko", "type": "book", "title": "吾輩は猫である"},
], ensure_ascii=False)


def test_bibtex_article_kept_and_written_back():
    art, book = loads(ARTICLE_BIB)
    assert (art.kind, art.journal, art.series, art.series_number) == ("article", "文学", "", "")
    assert (book.kind, book.journal) == ("book", "")
    out = dumps([art, book], "bibtex")
    assert out.startswith("@article{")
    assert "journal = {文学}" in out
    assert "number" not in out
    assert "\n@book{" in out
    again = loads(out)
    assert [(b.kind, b.journal) for b in again] == [("article", "文学"), ("book", "")]


def test_ris_jour_journal_is_not_series():
    art, book = loads(ARTICLE_RIS)
    assert (art.kind, art.journal, art.series) == ("JOUR", "文学", "")
    assert (book.kind, book.series) == ("book", "岩波文庫")
    out = dumps([art, book], "ris")
    assert out.startswith("TY  - JOUR\n")
    assert "T2  - 文学" in out
    assert "TY  - BOOK" in out
    assert [(b.kind, b.journal, b.series) for b in loads(out)] == [("JOUR", "文学", ""), ("book", "", "岩波文庫")]


def test_ris_jour_with_series_in_t3():
    ris = "TY  - JOUR\nTI  - 題名\nT2  - 文学\nT3  - 特集\nER  - \n"
    art = loads(ris)[0]
    assert (art.journal, art.series) == ("文学", "特集")
    out = to_ris(art)
    assert "T2  - 文学\nT3  - 特集\n" in out


def test_csl_article_kept_and_written_back():
    art, book = loads(ARTICLE_CSL)
    assert (art.kind, art.journal, art.series) == ("article-journal", "文学", "")
    assert book.kind == "book"
    items = json.loads(dumps([art, book], "csl"))
    assert items[0]["type"] == "article-journal" and items[0]["container-title"] == "文学"
    assert items[1]["type"] == "book" and "container-title" not in items[1]


def test_biblatex_journaltitle_and_inproceedings_booktitle():
    bib = "@article{a, title={T}, journaltitle={文学}}\n@inproceedings{b, title={T}, booktitle={会議録}}\n"
    art, paper = loads(bib)
    assert (art.kind, art.journal) == ("article", "文学")
    assert (paper.kind, paper.journal) == ("inproceedings", "会議録")
    out = dumps([art, paper], "bibtex")
    assert "journal = {文学}" in out
    assert "booktitle = {会議録}" in out and "journal = {会議録}" not in out


def test_convert_across_formats_keeps_type_as_written():
    art = loads(ARTICLE_RIS)[0]
    assert to_csl(art)["type"] == "JOUR"
    assert to_bibtex(art).startswith("@JOUR{")


def test_kind_and_journal_in_json_only_when_not_a_book():
    art, book = loads(ARTICLE_BIB)
    assert art.to_dict()["kind"] == "article" and art.to_dict()["journal"] == "文学"
    d = book.to_dict()
    assert "kind" not in d and "journal" not in d
    # exporters treat BOOK / Book as books; JSON should too, even if journal is set
    handmade = Book(isbn="", title="x", kind="BOOK", journal="文学")
    assert "kind" not in handmade.to_dict() and "journal" not in handmade.to_dict()


def test_lookup_results_are_books():
    b = _book_from("9784480076441")
    assert b.kind == "book" and b.journal == ""
    assert to_bibtex(b).startswith("@book{") and to_ris(b).startswith("TY  - BOOK\n")
    assert to_csl(b)["type"] == "book"


def test_kind_case_and_cli_convert(tmp_path, capsys):
    from hondana.__main__ import main

    assert loads("@BOOK{k, title={T}}\n")[0].kind == "book"
    art = loads("@Article{k, title={T}, journal={文学}}\n")[0]
    assert (art.kind, art.journal) == ("Article", "文学")
    assert loads("TY  - book\nTI  - T\nER  - \n")[0].kind == "book"
    csl = loads('{"type":"Book","title":"T","container-title":"J"}')[0]
    assert csl.kind == "book" and csl.journal == ""
    mixed = loads('{"type":"Article-Journal","title":"T","container-title":"文学"}')[0]
    assert (mixed.kind, mixed.journal) == ("Article-Journal", "文学")

    src = tmp_path / "note.bib"
    src.write_text("@book{k, title={T}, abstract={一行目\n二行目}}\n", encoding="utf-8")
    assert main(["convert", str(src), "--to", "json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out[0]["description"] == "一行目\n二行目"
    assert "kind" not in out[0] and "journal" not in out[0]
