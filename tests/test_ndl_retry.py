"""One retry of an NDL request that gets HTTP 429 (no live network, no real sleeping)."""
import json

import pytest

import hondana
from hondana import RateLimited, cached, lookup, lookup_id, lookup_many, search
from hondana.__main__ import main

ISBN = "9784003101018"
BIB = """<dcndl:BibResource>
  <dcterms:title>吾輩は猫である</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>夏目, 漱石</foaf:name></foaf:Agent></dcterms:creator>
  <dc:creator>夏目漱石 著</dc:creator>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">90035836</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">4-00-310101-4</dcterms:identifier>
</dcndl:BibResource>"""
OK = (200, "<searchRetrieveResponse><records><record><recordData>%s</recordData></record></records></searchRetrieveResponse>" % BIB)
LIMITED = (429, "")


def _seq(host, answers, calls):
    """Answer requests whose url contains ``host`` from ``answers``, in order."""
    it = iter(answers)

    def fetch(url, params, timeout):
        calls.append(url)
        if host in url:
            return next(it)
        return 404, ""
    return fetch


def test_429_then_ok_is_retried_once(no_real_sleep_on_429):
    calls, notes = [], []
    b = lookup(ISBN, order=("ndl",), fetch=_seq("ndlsearch", [LIMITED, OK], calls),
               on_error=lambda n, e: notes.append((n, e)))
    assert b and b.title == "吾輩は猫である"
    assert len(calls) == 2 and no_real_sleep_on_429 == [3.0]
    assert [n for n, _ in notes] == ["ndl"] and isinstance(notes[0][1], RateLimited)
    assert "retrying once after 3 s" in str(notes[0][1])


def test_still_429_gives_up_after_one_retry(no_real_sleep_on_429):
    calls, notes = [], []
    b = lookup(ISBN, order=("ndl",), fetch=_seq("ndlsearch", [LIMITED] * 5, calls),
               on_error=lambda n, e: notes.append(str(e)))
    assert b is None and len(calls) == 2 and no_real_sleep_on_429 == [3.0]
    assert len(notes) == 2 and "retrying" in notes[0] and "giving up" in notes[1]


def test_retry_false_changes_nothing(no_real_sleep_on_429):
    calls, notes = [], []
    b = lookup(ISBN, order=("ndl",), retry=False, fetch=_seq("ndlsearch", [LIMITED, OK], calls),
               on_error=lambda n, e: notes.append(e))
    assert b is None and len(calls) == 1 and notes == [] and no_real_sleep_on_429 == []


def test_only_ndl_is_retried(no_real_sleep_on_429):
    calls = []
    assert lookup(ISBN, order=("openbd",), fetch=_seq("openbd", [LIMITED], calls)) is None
    assert len(calls) == 1 and no_real_sleep_on_429 == []
    calls = []
    assert lookup(ISBN, order=("google",), fetch=_seq("googleapis", [LIMITED], calls)) is None
    assert len(calls) == 1 and no_real_sleep_on_429 == []


def test_other_statuses_are_not_retried(no_real_sleep_on_429):
    calls = []
    assert lookup(ISBN, order=("ndl",), fetch=_seq("ndlsearch", [(503, "")], calls)) is None
    assert len(calls) == 1 and no_real_sleep_on_429 == []


def test_retry_also_covers_the_extra_ndl_request_for_roles(no_real_sleep_on_429):
    obd = (200, json.dumps([{"summary": {"title": "吾輩は猫である", "author": "夏目漱石"}}]))
    calls = []

    def fetch(url, params, timeout):
        calls.append(url)
        if "openbd" in url:
            return obd
        return [LIMITED, OK][sum("ndlsearch" in c for c in calls) - 1]
    b = lookup(ISBN, fetch=fetch)
    assert b.source == "openBD+NDL" and b.contributors == [("夏目, 漱石", "author")]
    assert no_real_sleep_on_429 == [3.0]


def test_lookup_id_retries(no_real_sleep_on_429):
    calls = []
    b = lookup_id(jpno="90035836", fetch=_seq("ndlsearch", [LIMITED, OK], calls))
    assert b and b.jpno == "90035836" and len(calls) == 2 and no_real_sleep_on_429 == [3.0]
    calls = []
    assert lookup_id(jpno="90035836", retry=False, fetch=_seq("ndlsearch", [LIMITED, OK], calls)) is None
    assert len(calls) == 1


def test_search_retries_sru_before_falling_back(no_real_sleep_on_429):
    calls = []
    hits = search("吾輩は猫である", sources=("ndl",), fetch=_seq("ndlsearch", [LIMITED, OK], calls))
    assert [h.title for h in hits] == ["吾輩は猫である"]
    assert len(calls) == 2 and all("/api/sru" in c for c in calls) and no_real_sleep_on_429 == [3.0]


def test_lookup_many_keeps_its_rate_and_retries(no_real_sleep_on_429):
    rates, calls = [], []
    out = lookup_many([ISBN, ISBN], order=("ndl",), rate=0.5, sleep=rates.append,
                      fetch=_seq("ndlsearch", [LIMITED, OK, OK], calls))
    assert [b.title for b in out] == ["吾輩は猫である"] * 2
    assert rates == [0.5] and no_real_sleep_on_429 == [3.0] and len(calls) == 3
    out = lookup_many([ISBN], order=("ndl",), retry=False, fetch=_seq("ndlsearch", [LIMITED, OK], []))
    assert out == [None]


def test_429_is_not_cached(no_real_sleep_on_429):
    calls = []
    b = lookup(ISBN, order=("ndl",), fetch=cached(_seq("ndlsearch", [LIMITED, OK], calls)))
    assert b and len(calls) == 2


def test_raw_is_the_final_body(no_real_sleep_on_429):
    b = lookup(ISBN, order=("ndl",), raw=True, fetch=_seq("ndlsearch", [LIMITED, OK], []))
    assert b and "<dcndl:BibResource>" in (b.raw or "")


def test_exported_and_never_raised():
    assert hondana.RateLimited is RateLimited and issubclass(RateLimited, Exception)


@pytest.mark.parametrize("argv, retry", [
    (["lookup", ISBN], True), (["lookup", ISBN, "--no-retry"], False),
])
def test_cli_lookup_flag(monkeypatch, argv, retry):
    import hondana.__main__ as cli
    seen = {}

    def fake_many(isbns, **kw):
        seen.update(kw)
        return [None]
    monkeypatch.setattr(cli, "lookup_many", fake_many)
    main(argv)
    assert seen["retry"] is retry


@pytest.mark.parametrize("argv, retry", [(["search", "猫"], True), (["search", "猫", "--no-retry"], False)])
def test_cli_search_flag(monkeypatch, argv, retry):
    import hondana.__main__ as cli
    seen = {}

    def fake_search(*a, **kw):
        seen.update(kw)
        return []
    monkeypatch.setattr(cli, "search", fake_search)
    main(argv)
    assert seen["retry"] is retry


def test_cli_lookup_id_flag(monkeypatch):
    import hondana.__main__ as cli
    seen = {}

    def fake_id(**kw):
        seen.update(kw)
        return None
    monkeypatch.setattr(cli, "lookup_id", fake_id)
    main(["lookup", "--jpno", "90035836", "--no-retry"])
    assert seen["retry"] is False
