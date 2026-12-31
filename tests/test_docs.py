"""Run every ```python block in docs/*.md and README*.md so the examples can't rot.

Network is stubbed: README examples call lookup() / search() without fetch=,
and loads(open("list.bib")). Docs recipes already pass their own fetch=.
"""
import io
import json
import pathlib
import re
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
BLOCK = re.compile(r"^```python\n(.*?)^```", re.S | re.M)

_OPENBD = json.dumps([{
    "summary": {
        "isbn": "9784003101018",
        "title": "吾輩は猫である",
        "author": "夏目漱石",
        "publisher": "岩波書店",
        "pubdate": "19900401",
        "cover": "https://cover.example/9784003101018.jpg",
    }
}])
_NDL_SRU = """<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource>
  <dcterms:title>吾輩は猫である</dcterms:title>
  <dc:creator>夏目漱石</dc:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>岩波書店</foaf:name></foaf:Agent></dcterms:publisher>
  <dcterms:issued>1990</dcterms:issued>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">978-4-00-310101-8</dcterms:identifier>
</dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>"""
_OL_SEARCH = json.dumps({"docs": [{
    "title": "I Am a Cat", "author_name": ["Natsume Soseki"],
    "first_publish_year": 1970, "isbn": ["9780804832410"],
}]})
_LIST_BIB = """@book{isbn9784003101018,
  title = {吾輩は猫である},
  author = {夏目漱石},
  publisher = {岩波書店},
  year = {1990},
  isbn = {978-4-00-310101-8}
}
"""


class _Resp:
    def __init__(self, status, body):
        self.status = status
        self._body = body.encode("utf-8") if isinstance(body, str) else body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _offline_urlopen(req, timeout=None):
    url = req.full_url if hasattr(req, "full_url") else str(req)
    if "api.openbd.jp" in url:
        return _Resp(200, _OPENBD)
    if "ndlsearch.ndl.go.jp" in url:
        return _Resp(200, _NDL_SRU)
    if "openlibrary.org/search" in url:
        return _Resp(200, _OL_SEARCH)
    raise urllib.error.HTTPError(url, 404, "offline stub", hdrs=None, fp=io.BytesIO())


def _example_files():
    files = sorted(DOCS.glob("*.md"))
    files += sorted(ROOT.glob("README*.md"))
    return files


def _blocks():
    for md in _example_files():
        for i, m in enumerate(BLOCK.finditer(md.read_text(encoding="utf-8"))):
            yield pytest.param(m.group(1), id=f"{md.stem}-{i}")


@pytest.fixture
def offline_examples(monkeypatch, tmp_path):
    monkeypatch.setattr(urllib.request, "urlopen", _offline_urlopen)
    monkeypatch.setattr("time.sleep", lambda _s: None)
    (tmp_path / "list.bib").write_text(_LIST_BIB, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.parametrize("code", list(_blocks()))
def test_doc_example_runs(code, offline_examples):
    exec(compile(code, "<doc>", "exec"), {"__name__": "__doc_example__"})


def test_recipes_has_examples():
    assert len([p for p in _blocks() if p.id.startswith("recipes-")]) >= 4


def test_readme_has_python_examples():
    ids = [p.id for p in _blocks()]
    assert any(i.startswith("README-") for i in ids)
    assert any(i.startswith("README.en-") for i in ids)
    assert any(i.startswith("README.ja-") for i in ids)


def test_cli_find_on_reference_text(capsys):
    from hondana.__main__ import main
    rc = main(["isbn", "--find", "ISBN 4-00-310101-4 / ISBN978-0-14-044913-6"])
    assert rc == 0
    assert capsys.readouterr().out.split() == ["978-4-00-310101-8", "978-0-14-044913-6"]
