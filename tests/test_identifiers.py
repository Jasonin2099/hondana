"""Library identifiers the sources already send: JP番号, NDLBibID, NCID."""
import json

from hondana import Book, lookup, to_bibtex, to_csl, to_ris
from hondana import __main__ as cli


def _only(host, resp):
    return lambda url, params, timeout: resp if host in url else (404, "")


def _sru(*bibs):
    recs = "".join("<record><recordData>%s</recordData></record>" % b for b in bibs)
    return (200, "<searchRetrieveResponse><records>%s</records></searchRetrieveResponse>" % recs)


NDL = _sru("""<dcndl:BibResource>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">4-915512-37-1</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/NDLBibID">000002844874</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">20016863</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/NIIBibID">BA44567890</dcterms:identifier>
</dcndl:BibResource>""")
CINII = (200, json.dumps({"@graph": [{"items": [{
    "title": "吾輩は猫である", "@id": "https://ci.nii.ac.jp/ncid/BA6465493X",
    "dc:creator": "夏目漱石著", "dc:date": "2003"}]}]}))


def test_ndl_identifiers():
    b = lookup("9784915512377", fetch=_only("ndl", NDL), order=("ndl",))
    assert (b.jpno, b.ndl_bibid, b.ncid) == ("20016863", "000002844874", "BA44567890")
    d = b.to_dict()
    assert d["jpno"] == "20016863" and d["ndl_bibid"] == "000002844874"


def test_cinii_ncid():
    b = lookup("9784101010014", fetch=_only("ci.nii", CINII), order=("cinii",))
    assert b.ncid == "BA6465493X"


def test_merge_keeps_identifiers():
    obd = (200, json.dumps([{"summary": {"title": "ハリー・ポッターと賢者の石"}}]))
    def fetch(url, params, timeout):
        return obd if "openbd" in url else NDL if "ndl" in url else (404, "")
    b = lookup("9784915512377", fetch=fetch, order=("openbd", "ndl"), merge=True)
    assert b.jpno == "20016863" and b.source == "openBD+NDL"


def test_identifiers_absent_from_dict_and_exports():
    b = Book(isbn="9784915512377", title="x", jpno="20016863", ncid="BA44567890")
    assert "ndl_bibid" not in b.to_dict()
    for text in (to_bibtex(b), to_ris(b), str(to_csl(b))):
        assert "20016863" not in text and "BA44567890" not in text


def test_table_shows_ids_column_only_when_present(monkeypatch, capsys):
    with_ids = Book(isbn="9784915512377", title="x", source="NDL", jpno="20016863", ndl_bibid="000002844874")
    plain = Book(isbn="9784003101018", title="y", source="openBD")
    table = cli._format_table([with_ids, plain])
    assert "IDS" in table.splitlines()[0]
    assert "JP:20016863 NDL:000002844874" in table
    assert "IDS" not in cli._format_table([plain])
