# Recipes

Short, copy-pasteable answers to "I have this mess, what do I call?". Every
Python block on this page runs offline as written and is executed by
`tests/test_docs.py`, so it stays in sync with the code.

- [Clean and de-duplicate a book list](#clean-and-de-duplicate-a-book-list)
- [Search a catalogue the way people type](#search-a-catalogue-the-way-people-type)
- [Check the ISBNs in a paper's reference list](#check-the-isbns-in-a-papers-reference-list)
- [Fill in missing metadata](#fill-in-missing-metadata)
- [Search by title or author](#search-by-title-or-author)
- [Look up a book with no ISBN](#look-up-a-book-with-no-isbn)
- [From the shell](#from-the-shell)
- [Export a reference list](#export-a-reference-list)
- [When NDL says HTTP 429](#when-ndl-says-http-429)
- [Sort a reading list in 五十音順](#sort-a-reading-list-in-五十音順)
- [Read an exported list back in](#read-an-exported-list-back-in)

## Clean and de-duplicate a book list

A list exported from a spreadsheet, a library app and a hand-typed note usually
has the same book three times: different widths, old and new kanji, ISBN-10 vs
ISBN-13, with or without hyphens. Build a key from the ISBN when there is one,
and from the folded title + author when there isn't. Keep the original text for
display.

```python
import csv, io
from hondana import dedupe

data = """title,author,isbn
吾輩は猫である,夏目漱石,4-00-310101-4
吾輩ハ猫デアル,夏目 漱石,9784003101018
ﾊﾘｰ･ﾎﾟｯﾀｰと賢者の石,J.K.ローリング,
ハリー・ポッターと賢者の石,J. K. ローリング,
「坊っちゃん」,夏目漱石,
"""

result = dedupe(csv.DictReader(io.StringIO(data)))
titles = [r["title"] for r in result.unique]
assert titles == ["吾輩は猫である", "ﾊﾘｰ･ﾎﾟｯﾀｰと賢者の石", "「坊っちゃん」"]
assert result.extra == 2
```

Notes:

- A valid ISBN (strict check digit) groups rows together; otherwise the key is
  the folded title + author. A row with an ISBN also joins any text-only row
  with the same folded title + author, so `吾輩ハ猫デアル` without an ISBN still
  meets `吾輩は猫である`.
- `to_isbn13(..., strict=True)` is used under the hood, so a typo'd check digit
  never merges two different books — those rows fall back to the text key.
  Flag them with `is_valid()` if you want to review them.
- Text keys match spelling variants, not different wording.
- For a looser match pass the same `fold()` opt-ins through to `dedupe`
  (`small_kana=True`, `itaiji=True`, `iteration_marks="expand"`, …).
- From the shell: `python -m hondana dedupe books.csv` reports the groups;
  `python -m hondana dedupe books.csv --unique clean.csv` writes the first
  spelling of each. Column names like `書名` / `著者` / `ISBN` are detected.

## Search a catalogue the way people type

Fold the catalogue once, fold each query, compare with `in`. That is enough for
"starts typing a title in any script and the right book shows up".

```python
from hondana import fold

catalogue = ["圖書館戦争", "ハリー・ポッターと賢者の石", "コーヒーが冷めないうちに", "時々、ボソッとロシア語でデレる"]
index = [(fold(t, iteration_marks="expand"), t) for t in catalogue]

def search(q):
    k = fold(q, iteration_marks="expand")
    return [t for folded, t in index if k and k in folded]

assert search("図書館") == ["圖書館戦争"]            # new form finds old form
assert search("图书馆") == ["圖書館戦争"]            # simplified too
assert search("ﾊﾘｰ ﾎﾟｯﾀｰ") == ["ハリー・ポッターと賢者の石"]
assert search("こーひー") == ["コーヒーが冷めないうちに"]
assert search("時時") == ["時々、ボソッとロシア語でデレる"]
```

`fold()` throws away `ー`, punctuation and case, so short queries over-match
(`コヒ` hits `コーヒー`). For ranking, compare the folded strings first and fall back
to the original text to break ties.

## Check the ISBNs in a paper's reference list

Pull every ISBN out of a bibliography, normalise it, and print it hyphenated.
`find_isbns()` only returns ISBNs with a valid check digit, so anything you can
see in the text but not in the result is worth a second look.

```python
import re
from hondana import find_isbns, hyphenate

refs = """
[1] 夏目漱石『吾輩は猫である』岩波書店, 1990. ISBN 4-00-310101-4
[2] 同上, ＩＳＢＮ９７８－４－００－３１０１０１－８（全角で書かれたもの）
[3] Dostoevsky, F. Crime and Punishment. Penguin, 2003. ISBN978-0-14-044913-6
[4] 誤植のある例. ISBN 978-4-00-310101-9
"""

found = find_isbns(refs)                     # de-duplicated, ISBN-13
assert [hyphenate(i) for i in found] == ["978-4-00-310101-8", "978-0-14-044913-6"]

# Lines that mention an ISBN but yielded nothing valid:
suspect = [line for line in refs.splitlines() if re.search(r"ISBN|ＩＳＢＮ", line) and not find_isbns(line)]
assert suspect == ["[4] 誤植のある例. ISBN 978-4-00-310101-9"]
```

`hyphenate()` uses compact tables generated from the ISBN International
Agency's RangeMessage.xml (Japan, English-language, China, Taiwan, and also
978-2, 978-3, 978-89, 979-…, and the rest of the official groups). Unassigned
ranges still come back un-hyphenated rather than guessed. Refresh the tables
with `python3 scripts/update_isbn_ranges.py` (the XML itself is not vendored).

## Fill in missing metadata

`lookup_many()` queries the sources in order, one ISBN after another, and keeps
the input order in its result (`None` where nothing was found). In real use you
drop the `fetch=` argument and it goes to the network; here a tiny fake stands in
for openBD so the example runs offline.

```python
import json
from hondana import cached, lookup_many

def fake_fetch(url, params, timeout):
    if "openbd" in url and params["isbn"] == "9784003101018":
        return 200, json.dumps([{"summary": {"title": "吾輩は猫である", "author": "夏目漱石",
                                             "publisher": "岩波書店", "pubdate": "19900401"}}])
    return 404, ""

fetch = cached(fake_fetch, ttl=24 * 3600)     # repeat ISBNs don't hit the API twice
books = lookup_many(["4-00-310101-4", "978-4-00-310101-8", "not an isbn"], fetch=fetch, rate=0)

assert [b.title if b else None for b in books] == ["吾輩は猫である", "吾輩は猫である", None]
assert books[0].to_dict()["year"] == "1990"
```

For real runs:

- Keep `rate` at `0.5`–`1` seconds or more; these are free public APIs.
- `merge=True` fills empty fields (publisher, year…) from later sources, at the
  cost of querying all of them.
- Pass `on_error=lambda name, err: print(name, err)` to see which source failed
  and why, and `timeouts={"ndl": 30}` if NDL Search is slow from where you are.


## Search by title or author

When you do not have an ISBN, `search()` queries NDL Search and Open Library
and ranks the hits with `fold()`, so typographic variants of the same title
float to the top. NDL is asked through SRU, the same API and the same record
as the ISBN lookup, so search hits carry `language`, every 責任表示 (a
translator is a translator, not an author), readings per person and the
original title of a translation. SRU has no relevance order (its default is
by title), so hondana fetches a window of up to 100 records and ranks them
itself before cutting to `limit` (a title that equals the query comes first,
then one whose main title before NDL's ` : ` subtitle equals it, then titles
that start with it or contain it); OpenSearch is only used when SRU fails
(timeout, HTTP 429, 5xx). A tiny fake stands in for the network here, as in
the other recipes.

```python
import json
from hondana import search

def fake_fetch(url, params, timeout):
    if "ndlsearch" in url:
        assert params["query"] == 'anywhere="吾輩は猫である"'
        return 200, """<searchRetrieveResponse><records><record><recordData>
        <dcndl:BibResource>
          <dcterms:title>吾輩は猫である</dcterms:title>
          <dcterms:creator><foaf:Agent><foaf:name>夏目, 漱石, 1867-1916</foaf:name></foaf:Agent></dcterms:creator>
          <dcterms:publisher><foaf:Agent><foaf:name>岩波書店</foaf:name></foaf:Agent></dcterms:publisher>
          <dcterms:issued>1990</dcterms:issued>
          <dcterms:language>jpn</dcterms:language>
          <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">978-4-00-310101-8</dcterms:identifier>
        </dcndl:BibResource></recordData></record></records></searchRetrieveResponse>"""
    if "openlibrary.org/search" in url:
        return 200, json.dumps({"docs": [
            {"title": "I Am a Cat", "author_name": ["Natsume Soseki"],
             "first_publish_year": 1970, "isbn": ["9780804832410"]}
        ]})
    return 404, ""

hits = search("吾輩は猫である", fetch=fake_fetch, limit=5)
assert hits[0].title == "吾輩は猫である" and hits[0].source == "NDL"
assert hits[0].isbn == "9784003101018" and hits[0].language == "ja"
assert any(h.title == "I Am a Cat" for h in hits)
```

`search("吾輩は猫である", author="夏目漱石")` also works, or pass `title=` and
`author=` separately. From the shell: `python -m hondana search "吾輩は猫である"`.

## Look up a book with no ISBN

Pre-1981 Japanese books often have only a JP番号, NDLBibID or NCID.
`lookup_id` takes exactly one of those and returns the same `Book` as
`lookup()`. JP番号 and NDLBibID go to NDL SRU (`onlyBib`, dcndl);
NCID goes to CiNii Books (the record URL, then OpenSearch if that fails).
Set `HONDANA_CINII_APPID` when you have one, same as the ISBN source.

```python
from hondana import lookup_id

# A compact NDL SRU body; a live call is just lookup_id(jpno="90035836").
sru = """<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource>
  <dcterms:title>吾輩は猫である</dcterms:title>
  <dcterms:creator><foaf:Agent><foaf:name>夏目, 漱石, 1867-1916</foaf:name></foaf:Agent></dcterms:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>岩波書店</foaf:name></foaf:Agent></dcterms:publisher>
  <dcterms:date>1990.4</dcterms:date>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/JPNO">90035836</dcterms:identifier>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/NDLBibID">000002041889</dcterms:identifier>
  <dcterms:language rdf:datatype="http://purl.org/dc/terms/ISO639-2">jpn</dcterms:language>
</dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>"""

book = lookup_id(jpno="90035836", fetch=lambda url, params, timeout: (200, sru))
assert book.title == "吾輩は猫である" and book.jpno == "90035836"
assert book.language == "ja" and book.issued == "1990-04"
assert book.to_bibtex().startswith("@book{jpno90035836,")
```

From the shell: `python -m hondana lookup --jpno 90035836`,
`--ndl-bibid 000002041889`, or `--ncid BA6465493X`. Do not mix these
flags with ISBNs.

When openBD has classification data, `lookup()` fills `Book.ccode` (the 4-digit
Japanese C-code, without a leading C) and `Book.ndc`. ONIX subject scheme 79 is
the bookseller genre code and is not treated as NDC.

`ndc_class()` (or `Book.ndc_info`) labels an NDC mark with its main class only.
hondana ships just the ten first-digit classes (第1次区分, NDC 新訂10版, as the
Japan Library Association lists them publicly); the full schedules are
copyrighted, so divisions and sections are not included.

```python
from hondana import Book, ndc_class

assert ndc_class("913.6").label == "文学"
assert ndc_class("NDC10:007.64").label_en == "General works"
assert ndc_class("K913") is None          # shelf prefixes are not NDC
book = Book("9784003101018", "吾輩は猫である", ndc="913.6")
assert book.to_dict()["ndc_class"] == {"main": "9", "label": "文学", "label_en": "Literature"}
```

## From the shell

The CLI reads its text from arguments or stdin, so it fits into pipes:

```bash
# Every valid ISBN in a manuscript, one per line, hyphenated
# (--find scans even when the input is a single word)
python -m hondana isbn --find < paper.txt

# Look them all up and print a table
python -m hondana isbn --find < paper.txt | xargs python -m hondana lookup --merge --format table

# Why do these two titles (not) match?
python -m hondana fold --explain "ﾊﾘｰ・ﾎﾟｯﾀｰ"

# Title search, no ISBN
python -m hondana search "吾輩は猫である"

# A known JP番号 (or --ndl-bibid / --ncid), no ISBN
python -m hondana lookup --jpno 90035836
```

## Export a reference list

`lookup()` returns a `Book`; turn that into something a citation manager
or a `.bib` file can eat. BibTeX, RIS and CSL-JSON are written in the
library itself — the usual converters (bibtexparser, rispy, citeproc-py,
betterbib) would have added dependencies, and `Book` only has a handful
of fields to map.

```python
from hondana import Book, dumps, to_bibtex, to_csl, to_ris

book = Book(
    isbn="9784003101018",
    title="吾輩は猫である",
    author="夏目漱石／著",
    publisher="岩波書店",
    year="1990",
)

bib = to_bibtex(book)
assert "@book{isbn9784003101018," in bib
assert "author = {夏目漱石}" in bib          # the trailing ／著 is dropped
assert "isbn = {978-4-00-310101-8}" in bib

assert "TY  - BOOK" in to_ris(book)
assert to_csl(book)["author"] == [{"literal": "夏目漱石"}]
assert to_csl(book)["issued"] == {"date-parts": [[1990]]}

# Several books at once (CSL-JSON becomes a JSON array):
other = Book(isbn="9780140449136", title="Crime and Punishment",
             author="Dostoyevsky, Fyodor", publisher="Penguin", year="2003")
csl = dumps([book, other], "csl")
assert csl.strip().startswith("[")

# Library authority forms (openBD / NDL): life dates dropped, people split,
# family and given kept apart.
cat = Book(isbn="9784915512377", title="ハリー・ポッターと賢者の石",
           author="Rowling,J.K,1965- 松岡,佑子")
assert "author = {Rowling, J.K and 松岡, 佑子}" in to_bibtex(cat)
assert to_csl(cat)["author"][1] == {"family": "松岡", "given": "佑子"}

# Roles: from Book.contributors (NDL 責任表示, openBD ONIX roles) or from
# role words in the author string. The translator is not an author.
tr = Book(isbn="9784873115658", title="リーダブルコード",
          author="Dustin Boswell/Trevor Foucher 著、角征典 訳")
assert "translator = {角征典}" in to_bibtex(tr)
assert to_csl(tr)["translator"] == [{"literal": "角征典"}]
```

A month from the source (`Book.issued`, e.g. `2003-06` from openBD `200306`
or NDL `2003.6`) is written as BibTeX `month = jun`, RIS `DA  - 2003/06` and
CSL `"date-parts": [[2003, 6]]`.

Series (岩波文庫 …), volume and edition go to BibTeX `series` / `volume` /
`edition`, RIS `T2` / `VL` / `ET` and CSL `collection-title` / `volume` /
`edition` when the source has them (NDL usually does; openBD has the series).
A number inside the series (新書 / 文庫 numbers) stays in the series string in
the ISBD form both NDL and openBD give it, `岩波新書 新赤版 ; 1994`; `volume`
is only the book's own 巻次 (`上`, `巻一`). The number on its own is also in
`Book.series_number` (`1994`), exported as BibTeX / biblatex `number` and CSL
`collection-number`; `loads()` reads them back without adding the number
twice. NDL's reading of the series name is kept as `Book.series_reading`, and
`sorted(books, key=lambda b: b.sort_key("series"))` orders by it, then by the
number.

Roles in each format: BibTeX `editor`, and the biblatex fields `translator`,
`illustrator` and `editora` + `editoratype = {collaborator}` for 監修; RIS
`A2` (editor) and `A4` (translator) — RIS has no tag for 監修 or
illustrators; CSL `editor`, `translator`, `illustrator`,
`editorial-director` (監修). openBD often sends no roles at all;
default `lookup()` then asks NDL once and fills every field still empty
from that response (roles, language, place, extent, identifiers, …).
Fields the first source already filled are kept. `merge=True` still
queries every source.

From the shell: `python -m hondana lookup --format bibtex 9784003101018`
(also `--format ris` and `--format csl`). To add kana sort keys for Japanese
LaTeX (off by default), pass `to_bibtex(book, readings="yomi")` for pBibTeX
`yomi` (jplain) or `readings="biblatex"` for `sortname` / `sorttitle`. Same
flag on the CLI: `--readings yomi`. The readings are the ones the source
already sent; nothing is guessed. Japan Search records also write the
metadata licence and 出典 credit line into the entry (BibTeX `copyright` /
`note`, RIS `N1`, CSL `license` / `note`); see [japan-search.md](japan-search.md). NDL ISBN lookups and title / author search use SRU so the book's language is filled in (OpenSearch usually omitted it; it is only the search fallback now). When the source states the book's language (NDL, Google Books, or openBD ONIX `Language` with `LanguageRole` 01), it is stored as `Book.language` (BCP 47, `ja`) and written as biblatex `langid`, RIS `LA` and CSL `language`. openBD `LanguageRole` 02 fills `Book.original_language` when that field is still empty.

## Cite a translation with its original title

Many Japanese style guides want 原著名 for a translated book. NDL records
it as a note, 「原タイトル: …」, together with the original language;
hondana keeps both on `Book.original_title` / `Book.original_language`
(nothing is guessed, and `dcndl:alternative` is not used because it can be
any other title form). BibTeX gets biblatex `origtitle` / `origlanguage`,
CSL-JSON gets `original-title`. RIS has no tag for it. Default `lookup()`
asks NDL once when the first source (openBD) lists a translator but no
original title, and fills every other missing field from that same
response.

```python
from hondana import lookup, to_bibtex

# A compact NDL SRU body (trimmed from a live record for 9784915512377).
sru = """<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource>
  <dcterms:title>ハリー・ポッターと賢者の石</dcterms:title>
  <dc:creator>J.K.ローリング 作</dc:creator>
  <dc:creator>松岡佑子 訳</dc:creator>
  <dcterms:description>原タイトル: Harry Potter and the philosopher's stone</dcterms:description>
  <dcndl:originalLanguage rdf:datatype="http://purl.org/dc/terms/ISO639-2">eng</dcndl:originalLanguage>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">4-915512-37-1</dcterms:identifier>
</dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>"""

book = lookup("9784915512377", order=("ndl",), fetch=lambda url, params, timeout: (200, sru))
assert book.original_title == "Harry Potter and the philosopher's stone"
assert book.original_language == "en"
assert "origtitle = {Harry Potter and the philosopher's stone}" in to_bibtex(book)
assert "origlanguage = {english}" in to_bibtex(book)
```

## Cite pages, place of publication and subtitle

NDL records carry more than the title and publisher, and the sources a default
lookup asks first (openBD, Google Books, Open Library) fill part of the same
fields. hondana keeps:

- `Book.extent` (`237p ; 21cm` as written), `Book.pages` (237, only when the
  first part is a plain `Np`; `xii, 237p`, `421p 図版` and `3冊` stay as
  extent only) and `Book.size` (`21cm`);
- `Book.publisher_place` (`東京`), the `dcndl:location` of the **first**
  publisher, as `publisher` lists them in order;
- `Book.subtitle`, the part of an NDL title after the ISBD ` : ` separator.
  `Book.title` is still the full title; `Book.main_title` is it without the
  subtitle.

Which source fills what:

| Source | `pages` | `extent` | `size` | `publisher_place` | `subtitle` |
|---|---|---|---|---|---|
| NDL SRU | plain `Np` | as written | yes | first publisher | after ` : ` |
| openBD | ONIX `Extent` (type 11, unit 03; publisher-supplied) | – | – | – | ONIX `Subtitle`, or a summary title in ` : ` form |
| Open Library | `number_of_pages` or a plain `N p.` | `pagination` | – | first of `publish_places` | – |
| Google Books | `pageCount` | – | – | – | `subtitle` |

When default `lookup()` already asks NDL for roles or the original title,
empty `extent` / `pages` / `size` / `publisher_place` are filled from that
NDL record too. `split_subtitle=False` still leaves `Book.subtitle` empty.
A subtitle from NDL is kept only when it belongs to the title in use.

openBD writes the main title and the ONIX subtitle apart; hondana joins them
into `title` as `main : sub`, exactly as NDL writes it, so `main_title` and
the exports behave the same for both. Google Books' `title` already joins the
subtitle with a full-width `：`; that is kept, and `main_title` and the BibTeX /
CSL exports split on it too (BibTeX read back joins with ` : `).

Exports use the standard fields where they exist. BibTeX: `address`
(biblatex reads it as `location`), `pagetotal`, and `title` + `subtitle`
(biblatex; classic BibTeX styles ignore `subtitle`). CSL-JSON:
`publisher-place`, `number-of-pages`, `dimensions`, and `title-short` (the
main title) next to the full `title`. RIS: `CY` for the place; the page total and
subtitle have no RIS tag, so `TI` keeps the whole title. `loads()` reads all
of these back except `extent`.

Splitting the subtitle is **on by default**. For classic BibTeX styles, or
when you want the title as one string, pass `split_subtitle=False` to
`lookup()`, `lookup_id()`, `lookup_many()` or `search()` (CLI:
`--no-split-subtitle`); `title` is the same either way, only `subtitle`
(and with it BibTeX `subtitle` and CSL `title-short`) is left out; this holds for
every source. A title is split only on ` : ` with spaces on both sides
(`Re:ゼロ` is not split); the ONIX and Google Books subtitles are explicit
fields. Only NDL SRU records carry `size` (not the OpenSearch fallback). A
merged record keeps a subtitle only when its title is the one the subtitle
belongs to: an openBD title without a subtitle plus a Google Books subtitle
leaves it empty, while `pages` and the place are still filled from the later
source.

```python
from hondana import lookup, to_bibtex, to_csl

# Trimmed from a live NDL SRU record for 9784873115658.
sru = """<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource>
  <dcterms:title>リーダブルコード : より良いコードを書くためのシンプルで実践的なテクニック</dcterms:title>
  <dc:creator>Dustin Boswell 著</dc:creator>
  <dcterms:publisher><foaf:Agent><foaf:name>オライリー・ジャパン</foaf:name><dcndl:location>東京</dcndl:location></foaf:Agent></dcterms:publisher>
  <dcterms:extent>237p ; 21cm</dcterms:extent>
  <dcterms:identifier rdf:datatype="http://ndl.go.jp/dcndl/terms/ISBN">978-4-87311-565-8</dcterms:identifier>
</dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>"""

fetch = lambda url, params, timeout: (200, sru)
book = lookup("9784873115658", order=("ndl",), fetch=fetch)
assert (book.pages, book.size, book.publisher_place) == (237, "21cm", "東京")
assert book.main_title == "リーダブルコード"
bib = to_bibtex(book)
assert "title = {リーダブルコード}" in bib and "subtitle = {より良い" in bib
assert "address = {東京}" in bib and "pagetotal = {237}" in bib
assert to_csl(book)["title-short"] == "リーダブルコード"

plain = lookup("9784873115658", order=("ndl",), fetch=fetch, split_subtitle=False)
assert plain.subtitle == "" and plain.title == book.title
assert "title = {リーダブルコード : より良い" in to_bibtex(plain)
```

## Book format, description and table of contents from openBD

openBD records can carry three more things that used to be dropped:

- `Book.format` — the book format (判型). ONIX `ProductFormDetail` (JPO code
  list 175) becomes a short name: `B108` → `A5`, `B109` → `B5`, `B110` → `B6`,
  `B111` → `文庫`, `B112` → `新書`, `B119` → `四六判`, `B128` → `菊判` … A code
  without a Japanese format name stays as the code. When ONIX has no code,
  `hanmoto.hankeidokuji` is used as written (`新書判`). It is not a measure, so
  it is not put in `Book.size` (NDL's `21cm`). JSON output only.
- `Book.description` — ONIX `CollateralDetail.TextContent` TextType 03
  (description), or 02 (short description) when there is no 03; when one type
  has several texts, the one for all audiences (`ContentAudience` 00) is
  preferred. It is the publisher's own text, kept as written.
- `Book.toc` — TextType 04, the table of contents, line breaks kept. JSON only.

The description is exported as biblatex `abstract`, CSL `abstract` and RIS
`AB`; a RIS value cannot contain a line break, so there it is written on one
line. `loads()` reads `abstract` and RIS `AB` (or `N2`) back into
`Book.description`. Many openBD records have none of these.

## Journal articles and other entry types read back

`loads()` used to read every record as a book. It now keeps the entry type of
a record that is not a book in `Book.kind`, as written (`article`, `JOUR`,
`article-journal` …), and the journal name in `Book.journal`:

| | type → `Book.kind` | journal → `Book.journal` |
|---|---|---|
| BibTeX | `@article` → `article` | `journal` / `journaltitle`; `booktitle` for `@inproceedings`, `@conference`, `@incollection`, `@inbook` |
| RIS | `TY  - JOUR` → `JOUR` | `T2` for `JOUR`, `EJOUR`, `MGZN`, `NEWS`, `ABST`, `JFULL` (`T3` is then the series) |
| CSL-JSON | `"type": "article-journal"` | `container-title` of any item whose type is not `book` |

`to_bibtex`, `to_ris` and `to_csl` write the type and the journal back as they
were read, also when converting to another format: a RIS `JOUR` record becomes
`@JOUR{…}` and `"type": "JOUR"`, because the types are not translated between
formats. Books (`@book`, `BOOK`, `book`, or no type) and every lookup result
keep `Book.kind == "book"` and export exactly as before. In JSON output,
`kind` and `journal` appear only for records that are not books. Other
article fields (issue, pages `12--34`) are still not kept.

## When NDL says HTTP 429

NDL Search limits simultaneous requests and answers `429` (a text/xml body,
no `Retry-After`). `lookup()`, `lookup_id()`, `lookup_many()` and `search()`
repeat that one NDL request once after `hondana.lookup.RETRY_WAIT` (3 s);
other sources are never retried, and `cached()` does not store a 429. `on_error`
gets a `RateLimited` before the wait and again if the retry is refused, so
you can log it. `retry=False` (CLI: `--no-retry`) turns it off, and
`lookup_many(rate=…)` still spaces the lookups.

```python
from hondana import RateLimited, lookup

sru = """<searchRetrieveResponse><records><record><recordData>
<dcndl:BibResource><dcterms:title>吾輩は猫である</dcterms:title></dcndl:BibResource>
</recordData></record></records></searchRetrieveResponse>"""
answers = iter([(429, ""), (200, sru)])
notes = []

book = lookup("9784003101018", order=("ndl",), fetch=lambda url, params, timeout: next(answers),
              on_error=lambda source, err: notes.append((source, err)))   # waits 3 s once
assert book.title == "吾輩は猫である"
assert notes[0][0] == "ndl" and isinstance(notes[0][1], RateLimited)
```

## Sort a reading list in 五十音順

NDL and openBD send readings (katakana) for many titles and authors; they are
kept on `Book.title_reading` / `Book.author_reading` and used by
`Book.sort_key()`. Nothing is guessed — for kanji with no reading, use a
reading generator such as pykakasi or SudachiPy yourself.

```python
from hondana import Book

books = [
    Book("1", "吾輩は猫である", author="夏目, 漱石",
         title_reading="ワガハイ ワ ネコ デ アル", author_reading="ナツメ, ソウセキ"),
    Book("2", "羅生門", author="芥川, 龍之介",
         title_reading="ラショウモン", author_reading="アクタガワ, リュウノスケ"),
    Book("3", "坊っちゃん", author="夏目, 漱石",
         title_reading="ボッチャン", author_reading="ナツメ, ソウセキ"),
]
assert [b.title for b in sorted(books, key=Book.sort_key)] == ["坊っちゃん", "羅生門", "吾輩は猫である"]
by_author = sorted(books, key=lambda b: b.sort_key("author"))
assert [b.title for b in by_author] == ["羅生門", "坊っちゃん", "吾輩は猫である"]
```

Sources often read only some of the people on a book (NDL reads the
translator 松岡佑子 but not J.K. Rowling, or reads 夏目漱石 but not his
English translator). `Book.person_readings` keeps *whose* reading each one
is, so `reading_of(name)` finds it, `sort_key("author")` uses the first
author's own reading (never a translator's) and `to_bibtex(readings="yomi")`
writes `yomi` whenever every author has one. `Book.author_reading` stays the
plain joined list.

```python
from hondana import Book

neko = Book("", "I am a cat", author="夏目, 漱石; Turner, Aiko",
            contributors=[("夏目, 漱石", "author"), ("Turner, Aiko", "translator")],
            person_readings=[("夏目, 漱石", "ナツメ, ソウセキ")])
assert neko.reading_of("夏目漱石") == "ナツメ, ソウセキ" and neko.reading_of("Turner, Aiko") == ""
assert "yomi = {ナツメ, ソウセキ}" in neko.to_bibtex(readings="yomi")
```

## Read an exported list back in

`loads()` (and `from_bibtex` / `from_ris` / `from_csl`) read the files the
exporters above write, so a list can go lookup → `.bib` → hand edits → back
into `Book` objects, or RIS → BibTeX. It only reads hondana's fields
(title, author, publisher, year, ISBN, and when present the metadata licence
and 出典 credit line) and a conservative subset of each
format: no `@string` macros, `#` concatenation or LaTeX accents. For arbitrary
files use bibtexparser, rispy or citeproc-py.

```python
from hondana import Book, dumps, loads

books = [
    Book(isbn="9784003101018", title="吾輩は猫である", author="夏目漱石／著",
         publisher="岩波書店", year="1990"),
    Book(isbn="9780140449136", title="Crime and Punishment",
         author="Dostoyevsky, Fyodor and McDuff, David", publisher="Penguin", year="2003"),
]
ris = dumps(books, "ris")

back = loads(ris)                       # format guessed: "ris"
assert back[0].isbn == "9784003101018"  # hyphenated on export, digits again
assert back[0].author == "夏目漱石"
assert back[1].author == "Dostoyevsky, Fyodor; McDuff, David"   # "; " between names
assert back[1].source == "ris"
assert dumps(back, "ris") == ris        # same text after a round trip

bib = dumps(back, "bibtex")             # RIS → BibTeX
assert loads(bib, "bibtex")[0].title == "吾輩は猫である"
```

From the shell: `python -m hondana convert list.ris --to bibtex` (input format
is guessed; `--from bibtex|ris|csl` to force it, `--to json|table|bibtex|ris|csl`).
