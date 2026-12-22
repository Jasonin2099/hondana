# Changelog

## Unreleased

Batch 12: missing fields from the extra NDL request `lookup()` already
makes, and language from openBD. No new sources and no new requests. Not
released yet.

### Added

- **Missing fields from the extra NDL request.** When the first source
  has no contributor roles, or lists a translator but no original title,
  default `lookup()` already asks NDL once. That response now fills every
  field still empty (`language`, `publisher_place`, `extent` / `pages` /
  `size`, JP番号 / NDLBibID, readings, original title, …), not only roles
  and the original title. Fields the first source already filled are
  kept. `split_subtitle=False` still leaves `Book.subtitle` empty. A
  subtitle from NDL is kept only when it belongs to the title in use.
  `source` becomes e.g. `openBD+NDL` when any field came from NDL. No
  extra request.
- **Language from openBD.** ONIX `DescriptiveDetail.Language`:
  `LanguageRole` 01 fills `Book.language`, 02 fills
  `Book.original_language` when still empty. Codes go through
  `language_tag()` (`jpn` → `ja`). A default lookup of a record that
  already has roles (so NDL is not asked) can now carry `language`.

### Fixed

- **NDL extent in full-width digits and letters.** Some NDL SRU and
  OpenSearch records write `dcterms:extent` / `dc:extent` as
  `２２２ｐ ; １６ｃｍ` (live: 9784101010021, 2026-12-22). `Book.extent` kept
  that string, but `pages` and `size` stayed empty, so JSON, CSL
  `number-of-pages` / `dimensions` and biblatex `pagetotal` missed them.
  Pages and size are now read after folding full-width digits and
  letters; `extent` is still the source’s own wording. ASCII extents
  (`237p ; 21cm`) are unchanged.

Batch 11: book format, description and table of contents from openBD, and the
entry type kept when reading files back. No new sources and no new requests.
Not released yet.

### Added

- **Book format (判型) from openBD.** `Book.format` is openBD's ONIX
  `ProductFormDetail` (JPO code list 175) as a short name: `B108` → `A5`,
  `B109` → `B5`, `B110` → `B6`, `B111` → `文庫`, `B112` → `新書`, `B119` →
  `四六判` … A code without a Japanese format name is kept as the code. When
  ONIX has no code, `hanmoto.hankeidokuji` is used as written (`新書判`).
  It is not put in `Book.size`, which stays NDL's measure (`21cm`). JSON
  output only; no citation format has a field for it. With `merge=True` it is
  filled like the other fields.
- **Description and table of contents from openBD.** ONIX
  `CollateralDetail.TextContent`: TextType 03 (description), else 02 (short
  description), fills `Book.description`, preferring the text for all audiences
  (`ContentAudience` 00); TextType 04 fills `Book.toc`, line breaks kept. Both
  are in JSON output. The description, the publisher's own text, is also
  exported as biblatex `abstract`, CSL `abstract` and RIS `AB` (RIS on one
  line, line breaks become spaces); `loads()` reads `abstract` and RIS `AB`
  (or `N2`) back. The table of contents is not exported.
- **Entry type kept when reading files back.** `loads()` keeps the type of a
  record that is not a book in `Book.kind`, as written: the BibTeX entry type
  (`article`), the RIS `TY` (`JOUR`) or the CSL `type` (`article-journal`).
  Books, and records without a type, stay `Book.kind == "book"`, as does every
  lookup result. The journal name is kept in `Book.journal`: BibTeX `journal` /
  `journaltitle` (`booktitle` for `@inproceedings`, `@conference`,
  `@incollection`, `@inbook`), RIS `T2` of `JOUR` / `EJOUR` / `MGZN` / `NEWS` /
  `ABST` / `JFULL` (their `T3` is the series), and CSL `container-title` of any
  item whose type is not `book`. The exporters write the type and the journal
  back as they were read, also when converting to another format (a RIS
  `JOUR` becomes `@JOUR` / `"type": "JOUR"`). Before, every record came back as
  a book, and a RIS `JOUR` record had its journal as `series`. `kind` and
  `journal` are in JSON output only for records that are not books.

### Fixed

- **BibTeX `abstract` keeps its line breaks.** `to_bibtex` already wrote a
  multiline `Book.description` with the line breaks; `loads()` collapsed every
  BibTeX field's whitespace, so reading that entry back turned the breaks into
  spaces. `abstract` now keeps them (CSL already did; RIS still writes one
  line). Other BibTeX fields still collapse wrapped lines.
- **JSON `kind` / `journal` follow the exporters.** `to_dict()` left `kind` in
  the output when it was `BOOK` or `Book`, and left `journal` on a book if it
  was set. Both are omitted for books, as for `kind == "book"`.


## 0.7.0 — 2026-12-16

Batch 8, Batch 9 and Batch 10, plus three fixes (#29, #32, #35): pages and
size, place of publication and the subtitle; pages, place and subtitle from
openBD, Open Library and Google Books, so a default lookup fills them too;
the series number on its own and the series reading; pages from the NDL
OpenSearch fallback.

Behaviour changes to know about:

- openBD records with an ONIX subtitle now have the full `main : sub` in
  `Book.title` (it used to be the main title only).
- BibTeX `title` is the main title only for books with a subtitle; the
  subtitle goes to biblatex `subtitle`. Classic BibTeX styles ignore
  `subtitle`, so use `split_subtitle=False` / `--no-split-subtitle` to keep
  the one-string title.
- openBD's series number (岩波新書 新赤版 1994) is no longer exported as the
  volume; it is joined to the series as NDL writes it
  (`岩波新書 新赤版 ; 1994`).

Batch 10: the series number on its own, pages from the NDL OpenSearch
fallback, and the series reading. No new sources and no new requests. Not
released yet.

### Added

- **Series number.** `Book.series_number` is the number within the series
  (新書 / 文庫 numbers: `1994`, `む-5-29`), the part after the ISBD ` ; `.
  `Book.series` is unchanged and keeps the number joined
  (`岩波新書 新赤版 ; 1994`). Filled from NDL `dcndl:seriesTitle` (SRU and
  OpenSearch) and from openBD's series number (the field #32 moved out of
  `volume`). Exported as BibTeX / biblatex `number` and CSL
  `collection-number`; RIS has no tag for it, so `T2` keeps the joined
  string. `loads()` reads them back: a series written with its number stays
  as it is, a name-only series with a separate number is joined
  (`岩波新書 新赤版` + `1994` → `岩波新書 新赤版 ; 1994`), and RIS reads the
  number from `T2`. A number openBD sends without a series name is still
  kept as `volume`, not as `series_number`.
  BibTeX `number` is read as the series number only for book-like entries;
  in `@article` / `@periodical` it is the issue, in `@report` /
  `@techreport` the report number and in `@patent` the patent number
  (biblatex manual, `number`), so those are not read as a series number.
- **Pages from NDL OpenSearch.** When title / author `search()` falls back
  to OpenSearch (SRU timeout, HTTP 429, 5xx), hits now carry `Book.extent`
  and `Book.pages` from `dc:extent` (`283p` → 283), with the same rule as
  SRU (`pages` only for a plain `Np`), and `Book.size` if the extent writes
  one. The place stays SRU-only (OpenSearch's `dcndl:publicationPlace` is a
  country code).
- **Series reading.** `Book.series_reading` keeps NDL's reading of the series
  (`イワナミ シンショ シンアカバン ; 1994`): `dcndl:transcription` inside
  `dcndl:seriesTitle` in SRU, `dcndl:seriesTitleTranscription` in OpenSearch.
  It is in JSON output; no citation format has a field for it. New
  `Book.sort_key("series")` sorts by it (or by `series` when there is no
  reading), then by the series number as a number (9 before 10); books
  without a series come last.


Batch 9: pages, place and subtitle from the sources a default `lookup()`
asks first, not only NDL SRU. No new sources and no new requests. Not
released yet.

### Added

- **openBD subtitle.** ONIX `TitleElement.Subtitle` fills `Book.subtitle` and
  is joined into `title` as `main : sub`, as NDL writes it, so `main_title`,
  BibTeX `title` + `subtitle` and CSL `title-short` behave the same for both. A
  summary title that is already `main : sub` is split as it stands (never
  joined twice); a subtitle that is inside the title behind another separator
  is not claimed. Only the main title's `TitleDetail` (`TitleType` 01) is read.
- **openBD page count.** ONIX `Extent` with `ExtentType` 11 (main content) and
  `ExtentUnit` 03 (pages) fills `Book.pages`, when the publisher supplied it.
  `Book.extent` stays empty (it is NDL's own wording).
- **Open Library pages and place.** From the Books API response we already
  fetch: `pagination` → `Book.extent`, `number_of_pages` (or a plain `N p.`
  pagination) → `Book.pages`, the first `publish_places` →
  `Book.publisher_place`.
- **Google Books page count and subtitle.** `volumeInfo.pageCount` →
  `Book.pages`, `volumeInfo.subtitle` → `Book.subtitle`. Its `title` is still
  joined with a full-width `：` (unchanged); `main_title` and the exports split
  on it, and CSL `loads()` now reads a `：`-joined `title-short` + `title`
  back into `subtitle`.
- `split_subtitle=False` / `--no-split-subtitle` covers all of these: `subtitle`
  stays empty, `title` and `pages` do not change. With `merge=True` a later
  source's subtitle is kept only when its title is the one used.

### Changed

- openBD records with an ONIX subtitle now have the full `main : sub` in
  `Book.title` (it used to be the main title only), also with
  `split_subtitle=False`, where only `Book.subtitle` is left out. BibTeX
  `title` is the main title and the subtitle moves to `subtitle` (see the
  Batch 8 note below).


Batch 8: what NDL SRU already sends about the physical book and its title.
Not released yet.

### Added

- **Pages and size.** `Book.extent` keeps NDL `dcterms:extent` as written
  (`237p ; 21cm`), `Book.pages` the page count when the first part is a plain
  `Np` (`xii, 237p`, `421p 図版` and `3冊` stay as extent only, `pages` is 0),
  and `Book.size` the `21cm` part. Exported as biblatex `pagetotal` and CSL
  `number-of-pages` / `dimensions`; `loads()` reads `pagetotal`,
  `number-of-pages` and `dimensions` back. RIS has no tag for them.
- **Place of publication.** `Book.publisher_place` is NDL `dcndl:location` of
  the first publisher (`東京`; a later publisher's place is not used).
  Exported as BibTeX `address` (biblatex reads it as `location`), RIS `CY` and
  CSL `publisher-place`; `loads()` reads them back (also biblatex `location`).
- **Subtitle, on by default.** NDL writes `main : sub` (ISBD).
  `Book.subtitle` keeps the part after the first ` : ` (spaces on both sides;
  `Re:ゼロ…` is not split); `Book.title` stays the full title and
  `Book.main_title` is it without the subtitle. BibTeX writes `title` (main) +
  biblatex `subtitle`, CSL keeps the full `title` and adds `title-short`
  (main), RIS keeps the whole title in `TI`. `loads()` joins BibTeX `title` +
  `subtitle` back into `Book.title`, and a CSL `title-short` that heads the
  title. `split_subtitle=False` (`lookup()`, `lookup_id()`, `lookup_many()`,
  `search()`; CLI `--no-split-subtitle`) leaves `subtitle` empty, so the
  exporters write the whole title as before. Only NDL records are split; with
  `merge=True` a subtitle is kept only when the merged title is the NDL one.
- **Search ranks an exact main title second.** Order is now: title equals the
  query (after `fold()`), main title before ` : ` equals it, title starts with
  it, contains it, other. The window and the requests are unchanged.

### Changed

- BibTeX `title` is the main title (the subtitle moves to `subtitle`) for NDL
  records with a ` : ` title. Classic BibTeX styles ignore `subtitle`: use
  `split_subtitle=False` / `--no-split-subtitle` to keep the one-string title.

### Fixed

- **openBD series number exported as the volume.** openBD's `summary.volume`
  is the number within the series (ONIX `Collection` `PartNumber`: 岩波新書
  新赤版 1994, ハヤカワ文庫 SF 2014, 新潮文庫 む-5-29 — checked live), but it
  went to `Book.volume`, so BibTeX / RIS / CSL said "volume 1994". It is now
  joined to the series as NDL writes it (`岩波新書 新赤版 ; 1994`) and
  `volume` stays empty. A number with no series name is still kept as
  `volume`.
- **Open Library year.** `publish_date` there is free text, and the year was
  the last four digits of it: `2015-03-03` gave `0303`, `1999 May 31` gave
  `9931` (both forms are common in Open Library records). Now it is the first
  run of exactly four digits, and ISO forms (`2015-03-03`, `1994-10`) also set
  `Book.issued`.

Install: `pip install hondana-ja==0.7.0`.

## 0.6.0 — 2026-12-03

Batch 6 and Batch 7: language, lookup by JP番号 / NDLBibID / NCID, optional
BibTeX readings, the original title of translations, NDL title search
through SRU, readings kept per person, and one retry on HTTP 429. NDL ISBN
lookups (and now title search) use SRU. Python 3.9 is the new minimum.

### Added

- **One retry on NDL HTTP 429.** NDL Search limits simultaneous requests and
  answers 429, which used to make a lookup or search silently come back
  empty. `lookup()`, `lookup_id()`, `lookup_many()` and `search()` now repeat
  such an NDL request once after `hondana.lookup.RETRY_WAIT` (3 s); other
  sources are not retried and `cached()` still does not store a 429.
  `on_error("ndl", RateLimited(…))` is called before the wait and again if the
  retry is refused too (`RateLimited` is exported from `hondana`; it is never
  raised). `retry=False` / CLI `--no-retry` turns it off. The wait is fixed
  because NDL sends no `Retry-After` (checked 2026-12-03) and `fetch` only
  returns status and body. `lookup_many(rate=…)` is unchanged.
- **Readings per person.** `Book.person_readings` is a list of
  `(name, reading)` for each person the source read (NDL `foaf:Agent` +
  `dcndl:transcription`, openBD ONIX `PersonName` + `collationkey`), with the
  names written as in `contributors`; `Book.reading_of(name)` looks one up
  (spacing, commas, width and old / new forms ignored). `author_reading`
  stays as it was (a plain list, for old code and files). Before, a source
  that read only some people (NDL reads 松岡佑子 but not J.K. Rowling, or
  reads 夏目漱石 but not his translator) gave a list that could not be matched
  to names, so BibTeX `yomi` / `sortname` were dropped. Now `yomi` /
  `sortname` are written whenever every exported author has a reading (a
  translator's reading is never used for an author; if one author has none
  the list is still left out, nothing is guessed), and
  `sort_key("author")` sorts on the first *author's* reading. `loads()` ties
  a `yomi` / `sortname` list back to the author names when it has one entry
  per author; `to_dict()` has `person_readings` only when set. Not filled
  by the OpenSearch fallback.
- **NDL title search through SRU.** `search()` / `hondana search` ask NDL
  with `anywhere="…"` or `title="…" AND creator="…"` (terms quoted, so AND /
  OR inside a title are not operators) instead of OpenSearch, so hits carry
  the same fields as an ISBN lookup: `language`, every 責任表示 in
  `contributors` with their roles, readings
  per person, series / edition, `original_title`, JP番号. SRU has no
  relevance order (default: by title; the exact title can be hundreds of hits
  down), so hondana asks for a window of `5 × limit` records (50 to 100,
  up to about 450 KB), ranks it with `fold()` as before and cuts to `limit`.
  OpenSearch is the fallback when SRU times out or answers with an error
  status (HTTP 429, 5xx); a search with no hits does not fall back. Result
  order can differ from 0.5.x for the same query (checked live: 人間失格 /
  太宰 now lists the exact titles first).
- **Original title of translations.** NDL's 「原タイトル: …」 note and
  `dcndl:originalLanguage` are kept on `Book.original_title` /
  `Book.original_language` (BCP 47, `en`) instead of being dropped; only
  the note is used (`dcndl:alternative` can be any title form). Exported as
  biblatex `origtitle` / `origlanguage` and CSL `original-title`; RIS has no
  tag for it. `loads()` reads them back (BibTeX, CSL). Default `lookup()`
  now also asks NDL once when the first source lists a translator but no
  original title (before: only when it had no roles at all); a failed
  request keeps the first record, and `order` without `"ndl"` skips it.
  `merge=True` fills the fields too. `to_dict()` has them only when set.
- **BibTeX readings (opt-in).** `to_bibtex(..., readings="yomi")` writes the
  source author reading as pBibTeX `yomi` (jplain / jalpha 五十音順);
  `readings="biblatex"` writes `sortname` / `sorttitle`. Off by default, so
  existing entries are unchanged. Nothing is guessed. CLI:
  `hondana lookup --format bibtex --readings yomi`. `loads()` reads the
  fields back onto `Book.author_reading` / `title_reading`.
- **Language.** `Book.language` is a BCP 47 tag (`ja`, `en`, `zh-CN`) from
  NDL `dcterms:language` (ISO 639-2 `jpn`) and Google Books `language`.
  Exported as biblatex `langid` (`japanese`), RIS `LA` and CSL `language`
  (both `ja`); `loads()` reads them back. pandoc's citeproc only title-cases
  titles whose language is English or unset, so English titles in a mixed
  list stay styled right. ISBN lookups at NDL now use SRU so this field is
  actually filled; OpenSearch usually omitted ``dcterms:language``. Title
  search follows (see "NDL title search" below).
- **Lookup without an ISBN.** `lookup_id(jpno=… | ndl_bibid=… | ncid=…)`
  (exactly one) looks a book up by JP番号 or NDLBibID through NDL SRU, or
  by NCID through CiNii Books, and returns the same `Book` as `lookup()`.
  The citation key falls back to `jpno…` / `ncid…` / `ndl…` when there is
  no ISBN. CLI: `hondana lookup --jpno 90035836` (also `--ndl-bibid`,
  `--ncid`); do not mix these with ISBNs. Same optional
  `HONDANA_CINII_APPID` as the ISBN source.


### Changed

- **NDL ISBN lookup uses SRU.** `lookup()` queries NDL SRU (`isbn=…`,
  dcndl, onlyBib) instead of OpenSearch. Failures (timeout, HTTP 429, no
  records) still return `None` or skip to the next source. Other field
  differences vs OpenSearch, all from the richer dcndl record: `issued`
  may include the month when OpenSearch only sent the year
  (`dcterms:date` `1990.4` vs year-only `dcterms:issued`); authors come
  from `foaf:name` (authority form, often with life dates — exporters
  still drop the dates); contributor roles come from the `dc:creator`
  責任表示 rather than the description line.

### Docs

- **Cover images.** The READMEs (zh/ja/en) now say which sources can fill
  `Book.cover` (openBD, Google Books, Open Library), that openBD covers
  have been sparse since 2023, that NDL Search ended its cover API on
  2026-03-31 (hondana never used it), and that a missing cover is not
  an error.


### Fixed

- `requires-python` said `>=3.8` since 0.3.0, but `import hondana` fails on
  Python 3.8 (`dict[str, str]` annotations in the ISBN range tables) and CI
  never ran 3.8, so pip happily installed a broken package there. The floor
  is now `>=3.9`, the lowest version CI tests, with per-version classifiers;
  a test keeps both in step with the CI matrix.
- NDL ISBN and JP番号 lookups lost every 責任表示 after the first: SRU
  sends one `dc:creator` per statement (「J.K.ローリング 作」「松岡佑子 訳」)
  and only the first was read, so translators and editors were exported as
  authors (or dropped from `contributors`). All statements are read now.
- `to_bibtex(..., readings=…)` wrote a reading that belonged to someone
  else when the source read only some of the people (openBD and NDL read
  松岡佑子 but not Rowling, so `yomi = {マツオカ, ユウコ}` sorted the book
  under マ). Readings are now written only when there is one per person, as
  `sort_key()` already did, and only for the people in `author`.

Install: `pip install hondana-ja==0.6.0`.

## 0.5.0 — 2026-11-29

Batch 5: getting the book data we already fetch right in exports —
authority-form names, contributor roles, source readings and 五十音順
sorting, series / volume / edition, month precision, and library
identifiers. Default `lookup()` now fills missing roles from NDL.

### Added

- **Contributor roles.** `Book.contributors` holds `(name, role)` pairs when
  the source states roles: NDL's 責任表示 (authority names kept when the
  counts match) and openBD's ONIX `ContributorRole`. Without it, role words
  in `Book.author` are used (`A、B著、C訳`). Roles map to BibTeX `editor`
  and biblatex `translator` / `illustrator` / `editora` (監修, with
  `editoratype = {collaborator}`), RIS `A2` (editor) / `A4` (translator),
  CSL `editor` / `translator` / `illustrator` / `editorial-director` (監修).
  A translator is no longer exported as an author. `loads()` reads the
  roles back. `parse_contributors()`, `role_of()`, `export.people()`.
  openBD often sends no roles; default `lookup()` then asks NDL once to
  fill them (see Fixed).
- **Readings from the source.** `Book.title_reading` / `Book.author_reading`
  from NDL (`dcndl:titleTranscription` / `creatorTranscription`) and openBD
  (ONIX `collationkey`), life dates dropped. Nothing is guessed.
- **五十音順:** `Book.sort_key()` (`by="title"` or `"author"`) and
  `gojuon_key()` sort by reading in Japanese dictionary order — voiced marks,
  small kana and `ー` only break ties; written text is the fallback, kana
  first, then Latin, then kanji without a reading. A partial NDL author
  reading (only some people read) is not used for the author key.
- **Series, volume, edition.** `Book.series` / `volume` / `edition` from
  openBD (`summary.series` / `volume`, ONIX `EditionStatement`) and NDL
  (`dcndl:seriesTitle` / `volume` / `edition`). Exported as BibTeX
  `series` / `volume` / `edition`, RIS `T2` / `VL` / `ET`, CSL
  `collection-title` / `volume` / `edition`, and read back by `loads()`.
  Bunko and shinsho citations usually need the series.
- **Month precision.** `Book.issued` (`2003-06`) from openBD `pubdate`
  (`200306`), NDL `dcterms:issued` (`2003.6`), Google Books and CiNii;
  `year` is unchanged. Exported as CSL `date-parts` `[[2003, 6]]`, BibTeX
  `month = jun` (the standard macro) and RIS `DA  - 2003/06`; read back by
  `loads()` (also `month = {6}`, `June`, biblatex `date`). The month is
  left out when its year differs from `year`. `issued_month()` parses the
  source forms.
- **Library identifiers.** `Book.jpno` (JP番号), `Book.ndl_bibid` and
  `Book.ncid` from NDL's typed `dc:identifier`s and CiNii's record URL.
  They appear in `to_dict()` / `--json` and as an `IDS` column in table
  output (only when a source sent one). Not written to BibTeX / RIS / CSL:
  none of them has a standard field there.

### Fixed

- **Default `lookup()` fills contributor roles from NDL.** openBD often
  sends no `ContributorRole`, so a translator (角征典 of リーダブルコード)
  was exported as an author unless `merge=True`. `lookup()` now makes one
  extra NDL request when the first source has no roles and `"ndl"` is in
  `order` but has not been tried yet. Other fields stay with the first
  source; if NDL fails, that record is kept as is. Omit `"ndl"` from
  `order` to skip the extra request. `merge=True` is unchanged.
- **Authority-form names in exports.** openBD and NDL send names like
  `夏目,漱石,1867-1916` or several people in one string
  (`Rowling,J.K,1965- 松岡,佑子`). BibTeX got `author = {夏目,漱石,1867-1916}`
  (read as family `夏目,漱石` / given `1867-1916`) and the two people above
  as one. Life dates are now dropped, packed strings split into people, and
  `family, given` kept apart for BibTeX, RIS and CSL (`family` / `given`,
  also for CJK names). New `parse_names()` / `Name` (`hondana.names`).
- Role words that also end given names (作 in 耕作, 文, 絵, 画) are only
  removed after a space, `∥`, `／` or in brackets, so `山田耕作` stays whole.
- NDL lookups and searches keep every `dc:creator`, not only the first, and
  read the `尾田/栄一郎` form as one person.

Install: `pip install hondana-ja==0.5.0`.

## 0.4.0 — 2026-11-28

Batch 4: richer classification labels, reading our own exports back in,
Japan Search as an opt-in source, and credit lines in the bibliography
formats.

### Added

- **C-code labels:** `decode_ccode()` / `Book.ccode_info` turn a Japanese
  C-code into 販売対象 / 発行形態 / 内容 (and 内容細目). CLI: `hondana ccode`.
  Table from the Japan ISBN Agency 利用の手引き 2025 (p. 24).
- **NDC ten classes:** `ndc_class()` / `Book.ndc_info` label an NDC mark
  with its main class only (0 総記 … 9 文学). CLI: `hondana ndc`. The
  finer NDC schedules are not bundled (copyright of the Japan Library
  Association).
- **`Book.cover`:** the cover URL already returned by openBD (and others)
  is now documented and tested. The image is never downloaded.
- **Import / convert:** `from_bibtex` / `from_ris` / `from_csl` and
  `loads()` read back the files hondana writes. CLI: `hondana convert`.
  `dumps(loads(text))` is a stable round trip.
- **Japan Search:** opt-in source for `search(sources=(…, "jpsearch"))`
  and `lookup(isbn, order=(…, "jpsearch"))` (exact ISBN match via SPARQL).
  Each database's terms are applied first; records keep `licence` and a
  出典 credit line (`Book.attribution`). See `docs/japan-search.md`.
- **ISBN registration-group names:** `registration_group()` and
  `hondana isbn --group` print the group name from the official
  RangeMessage table we already ship (`group` / `group_name` in `--json`).
- **Export credits:** BibTeX, RIS and CSL-JSON now carry the Japan Search
  metadata licence and 出典 line when present:
  - BibTeX: `copyright` (licence), `note` (credit line)
  - RIS: `N1` for the credit line, plus an `N1` line `Licence: …`
  - CSL-JSON: `license`, `note`

  These fields describe the *metadata*, not the book's own copyright.
  Records without a credit line export exactly as in 0.3.0. `loads()`
  reads them back.

### Fixed

- BibTeX escaping of backslash, tilde and caret ran in more than one pass,
  so a backslash came out as "\{\}" in LaTeX. Specials are now replaced in a single pass.

Install: `pip install hondana-ja==0.4.0`.
