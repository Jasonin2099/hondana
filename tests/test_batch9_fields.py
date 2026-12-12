"""Batch 9: pages, place and subtitle from the sources lookup() already calls.

The fixtures are shaped like the openBD / Open Library records checked on
2026-12-12 (trimmed to the fields read here); Google Books follows its
documented volumeInfo. Nothing here calls the network.
"""
import json

import pytest

from hondana import Book, dumps, loads, lookup, lookup_many, to_bibtex, to_csl, to_ris
from hondana.__main__ import main
from hondana.lookup import _ol_pages, _ol_place, _openbd, _openbd_pages, _openbd_title, _positive_int

ISBN = "9784480076441"


def _obd(title="女の氏名誕生", onix=None, summary=None):
    rec = {"summary": {"isbn": ISBN, "title": title, "author": "水田珠枝", "publisher": "筑摩書房", "pubdate": "20150110", **(summary or {})}}
    if onix is not None:
        rec["onix"] = {"DescriptiveDetail": onix}
    return rec


def _title_detail(sub=None, title_type="01", main="女の氏名誕生"):
    el = {"TitleElementLevel": "01", "TitleText": {"collationkey": "オンナ ノ シメイ タンジョウ", "content": main}}
    if sub is not None:
        el["Subtitle"] = sub
    return {"TitleType": title_type, "TitleElement": el}


SUB = {"collationkey": "ヒトナ エ ノ コダワリ ハ", "content": "人名へのこだわりはいかにして生まれたのか"}
EXTENT = [{"ExtentType": "11", "ExtentValue": "368", "ExtentUnit": "03"}]


def _fetch(**sources):
    def fetch(url, params, timeout):
        for host, resp in sources.items():
            if host in url:
                return resp
        return 404, ""
    return fetch


def _openbd_only(rec):
    return _fetch(**{"api.openbd.jp": (200, json.dumps([rec]))})


# --- openBD subtitle -----------------------------------------------------------

def test_onix_subtitle_is_joined_into_title_like_ndl():
    b = _openbd(ISBN, _openbd_only(_obd(onix={"TitleDetail": _title_detail(SUB)})))
    assert b.title == "女の氏名誕生 : 人名へのこだわりはいかにして生まれたのか"
    assert b.subtitle == "人名へのこだわりはいかにして生まれたのか"
    assert b.main_title == "女の氏名誕生"
    assert b.title_reading == "オンナ ノ シメイ タンジョウ"  # still the source's own reading of the main title


def test_onix_subtitle_exports_like_ndl():
    b = lookup(ISBN, fetch=_openbd_only(_obd(onix={"TitleDetail": _title_detail(SUB), "Extent": EXTENT})), order=("openbd",))
    bib = to_bibtex(b)
    assert "title = {女の氏名誕生}" in bib and "subtitle = {人名へのこだわりはいかにして生まれたのか}" in bib
    assert "pagetotal = {368}" in bib
    csl = to_csl(b)
    assert csl["title"] == b.title and csl["title-short"] == "女の氏名誕生" and csl["number-of-pages"] == "368"
    assert "TI  - 女の氏名誕生 : 人名へのこだわりはいかにして生まれたのか" in to_ris(b)
    # and the exports read back to the same book
    for fmt in ("bibtex", "csl"):
        back = loads(dumps(b, fmt))[0]
        assert (back.title, back.subtitle, back.pages) == (b.title, b.subtitle, 368), fmt


def test_isbd_summary_title_gives_the_subtitle_and_is_not_joined_twice():
    rec = _obd("社会学の新地平 : ウェーバーからルーマンへ", onix={"TitleDetail": _title_detail(SUB, main="社会学の新地平")})
    b = _openbd(ISBN, _openbd_only(rec))
    assert b.title == "社会学の新地平 : ウェーバーからルーマンへ"
    assert b.subtitle == "ウェーバーからルーマンへ" and b.main_title == "社会学の新地平"
    # no ONIX at all
    b = _openbd(ISBN, _openbd_only(_obd("リーダブルコード : より良いコードを書くための…")))
    assert (b.main_title, b.subtitle) == ("リーダブルコード", "より良いコードを書くための…")


def test_summary_title_without_either_form_is_unchanged():
    b = _openbd(ISBN, _openbd_only(_obd("吾輩は猫である")))
    assert (b.title, b.subtitle, b.pages) == ("吾輩は猫である", "", 0)
    b = _openbd(ISBN, _openbd_only(_obd("Re:ゼロから始める異世界生活", onix={"TitleDetail": _title_detail(main="Re:ゼロ")})))
    assert (b.title, b.subtitle) == ("Re:ゼロから始める異世界生活", "")


def test_onix_subtitle_already_inside_the_summary_title():
    colon = _openbd(ISBN, _openbd_only(_obd("女の氏名誕生：人名", onix={"TitleDetail": _title_detail({"content": "人名"})})))
    assert colon.title == "女の氏名誕生：人名" and colon.subtitle == "人名" and colon.main_title == "女の氏名誕生"
    # another separator: the title is left alone and no subtitle is claimed
    other = _openbd(ISBN, _openbd_only(_obd("女の氏名誕生　人名", onix={"TitleDetail": _title_detail({"content": "人名"})})))
    assert other.title == "女の氏名誕生　人名" and other.subtitle == ""


@pytest.mark.parametrize("detail, sub", [
    (_title_detail("副題あり"), "副題あり"),            # plain string
    (_title_detail({"content": "  副題 \n あり "}), "副題 あり"),
    (_title_detail({"content": ""}), ""),
    (_title_detail({"collationkey": "x"}), ""),
    (_title_detail("副題", title_type="02"), ""),       # an alternative title, not this book's
    ([_title_detail("別", title_type="02"), _title_detail("本当")], "本当"),
    ({"TitleType": "01", "TitleElement": [{"TitleText": {"content": "主"}}, {"TitleText": {"content": "x"}, "Subtitle": {"content": "後"}}]}, "後"),
    (None, ""),
    ("odd", ""),
])
def test_onix_subtitle_shapes(detail, sub):
    onix = {} if detail is None else {"TitleDetail": detail}
    title, got = _openbd_title("主題", {"onix": {"DescriptiveDetail": onix}})
    assert got == sub
    assert title == ("主題 : " + sub if sub else "主題")


def test_malformed_onix_does_not_break_lookup():
    for onix in ({"TitleDetail": [None, 3, "x"]}, {"Extent": ["x", None, 5]}, None):
        rec = _obd()
        rec["onix"] = {"DescriptiveDetail": onix}
        b = _openbd(ISBN, _openbd_only(rec))
        assert (b.title, b.subtitle, b.pages) == ("女の氏名誕生", "", 0)


# --- openBD page count ----------------------------------------------------------

@pytest.mark.parametrize("extent, pages", [
    (EXTENT, 368),
    (EXTENT[0], 368),                                                        # a single object
    ([{"ExtentType": "11", "ExtentValue": " 0368 ", "ExtentUnit": "03"}], 368),
    ([{"ExtentType": "11", "ExtentValue": 368, "ExtentUnit": "03"}], 368),   # a number
    ([{"ExtentType": "08", "ExtentValue": "400", "ExtentUnit": "03"}, *EXTENT], 368),  # other kinds skipped
    ([{"ExtentType": "11", "ExtentValue": "10", "ExtentUnit": "03"}, {"ExtentType": "11", "ExtentValue": "20", "ExtentUnit": "03"}], 10),
    ([{"ExtentType": "11", "ExtentValue": "368", "ExtentUnit": "02"}], 0),   # 02 = hours
    ([{"ExtentType": "08", "ExtentValue": "368", "ExtentUnit": "03"}], 0),   # 08 = total numbered pages
    ([{"ExtentType": "11", "ExtentValue": "xii", "ExtentUnit": "03"}], 0),
    ([{"ExtentType": "11", "ExtentValue": "0", "ExtentUnit": "03"}], 0),
    ([{"ExtentType": "11", "ExtentValue": "3.5", "ExtentUnit": "03"}], 0),
    ([{"ExtentType": "11", "ExtentValue": "", "ExtentUnit": "03"}], 0),
    ([], 0), (None, 0),
])
def test_openbd_pages(extent, pages):
    assert _openbd_pages({"onix": {"DescriptiveDetail": {"Extent": extent}}}) == pages


def test_openbd_pages_leave_extent_empty_and_export():
    b = lookup(ISBN, fetch=_openbd_only(_obd(onix={"Extent": EXTENT})), order=("openbd",))
    assert b.pages == 368 and b.extent == "" and b.size == ""
    d = b.to_dict()
    assert d["pages"] == 368 and "extent" not in d
    assert to_csl(b)["number-of-pages"] == "368" and "pagetotal = {368}" in to_bibtex(b)
    assert _openbd_pages({}) == 0 and _openbd_pages({"onix": {}}) == 0
    # the helpers also cope with a record whose DescriptiveDetail is not an object
    assert _openbd_pages({"onix": {"DescriptiveDetail": "odd"}}) == 0
    assert _openbd_title("主題", {"onix": {"DescriptiveDetail": "odd"}}) == ("主題", "")


# --- split_subtitle=False ---------------------------------------------------------

def test_opt_out_drops_the_subtitle_but_not_the_title_or_pages():
    f = _openbd_only(_obd(onix={"TitleDetail": _title_detail(SUB), "Extent": EXTENT}))
    on = lookup(ISBN, fetch=f, order=("openbd",))
    off = lookup(ISBN, fetch=f, order=("openbd",), split_subtitle=False)
    assert off.subtitle == "" and off.title == on.title and off.pages == 368
    assert "title = {女の氏名誕生 : 人名へ" in to_bibtex(off) and "subtitle" not in to_bibtex(off)
    assert "title-short" not in to_csl(off)
    assert lookup_many([ISBN], fetch=f, order=("openbd",), split_subtitle=False)[0].subtitle == ""
    assert lookup_many([ISBN], fetch=f, order=("openbd",))[0].subtitle == on.subtitle
    assert lookup(ISBN, fetch=f, order=("openbd",), merge=True, split_subtitle=False).subtitle == ""
    assert lookup(ISBN, fetch=f, order=("openbd",), merge=True).subtitle == on.subtitle


# --- Open Library ---------------------------------------------------------------

OL_ISBN = "9784873115658"
OL_REC = {"title": "Making Things", "authors": [{"name": "A. Writer"}], "publishers": [{"name": "O'Reilly"}],
          "publish_date": "2012", "pagination": "x, 190 p.", "publish_places": [{"name": "Sebastopol, Calif."}, {"name": "Tokyo"}]}


def _ol(**over):
    rec = {**OL_REC, **over}
    rec = {k: v for k, v in rec.items() if v is not None}
    return _fetch(**{"openlibrary.org/api/books": (200, json.dumps({"ISBN:" + OL_ISBN: rec}))})


def test_open_library_extent_and_place_without_a_plain_page_count():
    b = lookup(OL_ISBN, fetch=_ol(), order=("openlibrary",))
    assert b.extent == "x, 190 p." and b.pages == 0 and b.publisher_place == "Sebastopol, Calif."


def test_open_library_number_of_pages_and_plain_pagination():
    assert lookup(OL_ISBN, fetch=_ol(number_of_pages=204), order=("openlibrary",)).pages == 204
    assert lookup(OL_ISBN, fetch=_ol(number_of_pages="204"), order=("openlibrary",)).pages == 204
    b = lookup(OL_ISBN, fetch=_ol(pagination="190 p."), order=("openlibrary",))
    assert (b.extent, b.pages) == ("190 p.", 190)
    # number_of_pages wins over the pagination text
    assert lookup(OL_ISBN, fetch=_ol(pagination="190 p.", number_of_pages=192), order=("openlibrary",)).pages == 192


@pytest.mark.parametrize("v, want", [
    ({"pagination": "190p."}, ("190p.", 190)),
    ({"pagination": "  190   p. "}, ("190 p.", 190)),
    ({"pagination": "xii, 190 p. :"}, ("xii, 190 p. :", 0)),
    ({"pagination": "190 p. ; 21 cm"}, ("190 p. ; 21 cm", 0)),
    ({"pagination": "2 v."}, ("2 v.", 0)),
    ({"pagination": "190 pages"}, ("190 pages", 0)),
    ({"number_of_pages": 0, "pagination": "9 p."}, ("9 p.", 9)),
    ({"number_of_pages": -3}, ("", 0)),
    ({"number_of_pages": True}, ("", 0)),
    ({"number_of_pages": "many"}, ("", 0)),
    ({}, ("", 0)),
])
def test_ol_pages(v, want):
    assert _ol_pages(v) == want


@pytest.mark.parametrize("places, want", [
    ([{"name": "Sebastopol, Calif."}], "Sebastopol, Calif."),
    ([{"name": ""}, {"name": "Tokyo"}], "Tokyo"),
    (["Tokyo"], "Tokyo"),
    ([{"name": "  New   York "}], "New York"),
    ({"name": "Kyoto"}, "Kyoto"),
    ([], ""), (None, ""), ([None, 3, {}], "3"),
])
def test_ol_place(places, want):
    assert _ol_place(places) == want


def test_open_library_export():
    b = lookup(OL_ISBN, fetch=_ol(number_of_pages=204), order=("openlibrary",))
    assert "address = {Sebastopol, Calif.}" in to_bibtex(b) and "pagetotal = {204}" in to_bibtex(b)
    csl = to_csl(b)
    assert csl["publisher-place"] == "Sebastopol, Calif." and csl["number-of-pages"] == "204"
    assert "CY  - Sebastopol, Calif." in to_ris(b)
    # Open Library never sets a Book.subtitle, so the title is exported whole
    assert b.subtitle == ""


def test_open_library_without_the_new_fields_is_unchanged():
    b = lookup(OL_ISBN, fetch=_ol(pagination=None, publish_places=None), order=("openlibrary",))
    assert (b.extent, b.pages, b.publisher_place) == ("", 0, "")


# --- Google Books -----------------------------------------------------------------

def _gb(**info):
    vi = {"title": "リーダブルコード", "authors": ["Dustin Boswell"], "publishedDate": "2012-06-23", **info}
    return _fetch(**{"googleapis.com": (200, json.dumps({"items": [{"volumeInfo": vi}]}))})


def test_google_pages_and_subtitle():
    b = lookup(OL_ISBN, fetch=_gb(subtitle="より良いコードを書くためのシンプルで実践的なテクニック", pageCount=237), order=("google",))
    assert b.pages == 237
    assert b.title == "リーダブルコード：より良いコードを書くためのシンプルで実践的なテクニック"  # unchanged join with a full-width colon
    assert b.subtitle == "より良いコードを書くためのシンプルで実践的なテクニック"
    assert b.main_title == "リーダブルコード"


def test_google_subtitle_exports_and_reads_back():
    b = lookup(OL_ISBN, fetch=_gb(subtitle="副題", pageCount=237), order=("google",))
    bib = to_bibtex(b)
    assert "title = {リーダブルコード}" in bib and "subtitle = {副題}" in bib and "pagetotal = {237}" in bib
    csl = to_csl(b)
    assert csl["title"] == "リーダブルコード：副題" and csl["title-short"] == "リーダブルコード" and csl["number-of-pages"] == "237"
    assert "TI  - リーダブルコード：副題" in to_ris(b)
    # CSL reads the full-width form back to the same split; BibTeX rejoins title + subtitle with " : "
    back = loads(dumps(b, "csl"))[0]
    assert back.subtitle == "副題" and back.pages == 237
    assert back.main_title == "リーダブルコード" and back.title.endswith("副題")
    bback = loads(bib)[0]
    assert (bback.title, bback.subtitle, bback.main_title) == ("リーダブルコード : 副題", "副題", "リーダブルコード")


def test_google_opt_out_keeps_the_title_and_pages():
    f = _gb(subtitle="副題", pageCount=237)
    off = lookup(OL_ISBN, fetch=f, order=("google",), split_subtitle=False)
    assert (off.title, off.subtitle, off.pages) == ("リーダブルコード：副題", "", 237)
    assert "title = {リーダブルコード：副題}" in to_bibtex(off) and "title-short" not in to_csl(off)
    assert lookup(OL_ISBN, fetch=f, order=("google",), merge=True, split_subtitle=False).subtitle == ""
    assert lookup(OL_ISBN, fetch=f, order=("google",), merge=True).subtitle == "副題"


@pytest.mark.parametrize("info, title, sub, pages", [
    ({}, "リーダブルコード", "", 0),
    ({"subtitle": ""}, "リーダブルコード", "", 0),
    ({"subtitle": "  "}, "リーダブルコード", "", 0),
    ({"subtitle": "副題"}, "リーダブルコード：副題", "副題", 0),
    ({"subtitle": "副題", "pageCount": "237"}, "リーダブルコード：副題", "副題", 237),
    ({"pageCount": 0}, "リーダブルコード", "", 0),
    ({"pageCount": -1}, "リーダブルコード", "", 0),
    ({"pageCount": True}, "リーダブルコード", "", 0),
    ({"pageCount": None}, "リーダブルコード", "", 0),
    ({"pageCount": "x"}, "リーダブルコード", "", 0),
])
def test_google_shapes(info, title, sub, pages):
    b = lookup(OL_ISBN, fetch=_gb(**info), order=("google",))
    assert (b.title, b.subtitle, b.pages) == (title, sub, pages)


def test_google_subtitle_already_in_the_title_is_not_repeated():
    b = lookup(OL_ISBN, fetch=_gb(title="リーダブルコード : 副題", subtitle="副題"), order=("google",))
    assert b.title == "リーダブルコード : 副題" and b.subtitle == "副題" and b.main_title == "リーダブルコード"
    inside = lookup(OL_ISBN, fetch=_gb(title="リーダブルコード　副題", subtitle="副題"), order=("google",))
    assert inside.title == "リーダブルコード　副題" and inside.subtitle == ""


def test_positive_int():
    assert [_positive_int(x) for x in (5, "5", " 07 ", 0, -2, "-2", True, False, None, "5p", 5.0, "")] == [5, 5, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0]


# --- merge=True -------------------------------------------------------------------

def test_merge_fills_pages_and_place_from_later_sources():
    f = _fetch(**{
        "api.openbd.jp": (200, json.dumps([_obd(onix={"TitleDetail": _title_detail(SUB)})])),
        "googleapis.com": (200, json.dumps({"items": [{"volumeInfo": {"title": "女の氏名誕生", "pageCount": 368}}]})),
        "openlibrary.org/api/books": (200, json.dumps({"ISBN:" + ISBN: {"title": "x", "publish_places": [{"name": "Tokyo"}], "pagination": "368 p."}})),
    })
    b = lookup(ISBN, fetch=f, order=("openbd", "google", "openlibrary"), merge=True)
    assert b.source == "openBD+Google Books+Open Library"
    assert b.pages == 368 and b.extent == "368 p." and b.publisher_place == "Tokyo"
    assert b.title.endswith(" : 人名へのこだわりはいかにして生まれたのか") and b.main_title == "女の氏名誕生"
    assert b.subtitle == "人名へのこだわりはいかにして生まれたのか"


def test_merge_keeps_a_later_subtitle_only_with_its_own_title():
    f = _fetch(**{
        "api.openbd.jp": (200, json.dumps([_obd()])),
        "googleapis.com": (200, json.dumps({"items": [{"volumeInfo": {"title": "女の氏名誕生", "subtitle": "副題", "pageCount": 368}}]})),
    })
    b = lookup(ISBN, fetch=f, order=("openbd", "google"), merge=True)
    assert b.title == "女の氏名誕生" and b.subtitle == ""  # the subtitle belongs to Google's longer title
    assert b.pages == 368


def test_default_lookup_asks_for_nothing_new():
    calls = []

    def fetch(url, params, timeout):
        calls.append(url)
        return 200, json.dumps([_obd(onix={"TitleDetail": _title_detail(SUB), "Extent": EXTENT})])
    b = lookup(ISBN, fetch=fetch, order=("openbd", "google", "openlibrary"))
    assert len(calls) == 1 and "openbd" in calls[0] and b.pages == 368
    calls.clear()  # with NDL in the order, the one role request to NDL is the same as before
    lookup(ISBN, fetch=fetch)
    assert [c.split("/")[2] for c in calls] == ["api.openbd.jp", "ndlsearch.ndl.go.jp"]


# --- CLI ----------------------------------------------------------------------------

def test_cli_json_has_the_new_fields(monkeypatch, capsys):
    import hondana.__main__ as cli
    book = _openbd(ISBN, _openbd_only(_obd(onix={"TitleDetail": _title_detail(SUB), "Extent": EXTENT})))
    monkeypatch.setattr(cli, "lookup_many", lambda isbns, **kw: [book])
    main(["lookup", ISBN, "--format", "json"])
    out = json.loads(capsys.readouterr().out)
    row = out[0] if isinstance(out, list) else out
    assert row["pages"] == 368 and row["subtitle"] == "人名へのこだわりはいかにして生まれたのか"
    assert "extent" not in row

