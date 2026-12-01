"""Authority-form name parsing (hondana.names) and its use in the exporters."""
import pytest

from hondana import Book, Name, lookup, parse_names, to_bibtex, to_csl, to_ris
from hondana.export import split_authors


@pytest.mark.parametrize("text, expected", [
    # openBD summary.author: compact authority form, life dates
    ("夏目,漱石,1867-1916", ["夏目, 漱石"]),
    # NDL / ONIX: spaced form
    ("夏目, 漱石, 1867-1916", ["夏目, 漱石"]),
    ("Rowling, J. K, 1965-", ["Rowling, J. K"]),
    # two people packed into one openBD string
    ("Rowling,J.K,1965- 松岡,佑子", ["Rowling, J.K", "松岡, 佑子"]),
    ("夏目,漱石 森,鷗外", ["夏目, 漱石", "森, 鷗外"]),
    # uncertain / open dates
    ("Smith, John, 1900?-1950?", ["Smith, John"]),
    ("某, 某, -1916", ["某, 某"]),
    ("某, 某, 生没年不詳", ["某, 某"]),
    # hondana.reimport's "; " and BibTeX "and"
    ("夏目, 漱石; 松岡, 佑子", ["夏目, 漱石", "松岡, 佑子"]),
    ("Dostoyevsky, Fyodor and McDuff, David", ["Dostoyevsky, Fyodor", "McDuff, David"]),
    # role words
    ("夏目漱石／著", ["夏目漱石"]),
    ("夏目漱石 [著]", ["夏目漱石"]),
    ("夏目漱石著", ["夏目漱石"]),
    ("尾田栄一郎∥著", ["尾田栄一郎"]),
    # 作 is part of the name unless separated
    ("山田耕作", ["山田耕作"]),
    ("山田耕作 作", ["山田耕作"]),
    # CJK with a space is family first
    ("夏目 漱石", ["夏目, 漱石"]),
    ("J. K. Rowling", ["J. K. Rowling"]),
    ("", []),
    ("1867-1916", []),
])
def test_parse_names(text, expected):
    assert [str(n) for n in parse_names(text)] == expected
    assert split_authors(text) == expected


def test_name_fields():
    assert parse_names("夏目,漱石,1867-1916") == [Name(family="夏目", given="漱石")]
    assert parse_names("夏目漱石") == [Name(literal="夏目漱石")]


NEKO = Book(isbn="9784101010014", title="吾輩は猫である", author="夏目,漱石,1867-1916",
            publisher="新潮社", year="2003")
POTTER = Book(isbn="9784915512377", title="ハリー・ポッターと賢者の石",
              author="Rowling,J.K,1965- 松岡,佑子", publisher="静山社", year="1999")


def test_bibtex_drops_life_dates_and_splits_people():
    assert "author = {夏目, 漱石}" in to_bibtex(NEKO)
    assert "1867" not in to_bibtex(NEKO)
    assert "author = {Rowling, J.K and 松岡, 佑子}" in to_bibtex(POTTER)


def test_ris_one_au_per_person():
    au = [l for l in to_ris(POTTER).splitlines() if l.startswith("AU  - ")]
    assert au == ["AU  - Rowling, J.K", "AU  - 松岡, 佑子"]


def test_csl_family_given_for_cjk_and_western():
    assert to_csl(NEKO)["author"] == [{"family": "夏目", "given": "漱石"}]
    assert to_csl(POTTER)["author"] == [
        {"family": "Rowling", "given": "J.K"},
        {"family": "松岡", "given": "佑子"},
    ]


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


NDL_TWO = _sru("""<dcndl:BibResource>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>Rowling, J. K, 1965-</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:creator><foaf:Agent><foaf:name>松岡, 佑子</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>静山社</foaf:name></foaf:Agent></dcterms:publisher>
  <dcterms:date>1999.12</dcterms:date>
</dcndl:BibResource>""")
NDL_SLASH = _sru("""<dcndl:BibResource>
  <dcterms:title>ONE PIECE</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>尾田/栄一郎</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>集英社</foaf:name></foaf:Agent></dcterms:publisher>
</dcndl:BibResource>""")


def _only_ndl(resp):
    def fetch(url, params, timeout):
        return resp if "ndl" in url else (404, "")
    return fetch


def test_ndl_keeps_every_creator():
    b = lookup("9784915512377", fetch=_only_ndl(NDL_TWO), order=("ndl",))
    assert b.author == "Rowling, J. K, 1965-; 松岡, 佑子"
    assert split_authors(b.author) == ["Rowling, J. K", "松岡, 佑子"]


def test_ndl_slash_form_is_one_person():
    b = lookup("9784088725093", fetch=_only_ndl(NDL_SLASH), order=("ndl",))
    assert split_authors(b.author) == ["尾田, 栄一郎"]
