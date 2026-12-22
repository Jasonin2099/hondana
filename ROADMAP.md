# Roadmap

Small steps, roughly one per day. Tick them off as they land.

- [x] Add GitHub Actions CI (Python 3.9–3.14, Windows)
- [x] Add 20 more kyujitai → shinjitai pairs (with tests)
- [x] Add 20 more simplified → shinjitai pairs, keep the "different character" exclusion list documented
- [x] `fold()`: option to fold small kana (ぁ→あ, っ→つ) for fuzzy matching
- [x] `fold()`: fold iteration marks (々 ゝ ゞ) — expand or drop, configurable
- [x] Handle voiced/semi-voiced combining marks (U+3099/U+309A) and spacing ゛ ゜ explicitly, with tests
- [x] ISBN: hyphenate ISBN-13 by registration group (978-4 Japan done; other groups later)
- [x] ISBN: `find_isbns()` should also catch "ISBN-10:" / "ISBN978…" without spaces, full-width digits and typographic dashes
- [x] Lookup: optional simple in-memory TTL cache wrapper for `fetch` (`cached()`)
- [x] Lookup: per-source timeout overrides (`timeouts={"ndl": 30}`)
- [x] Lookup: return the raw source payload behind a flag for debugging (`lookup(..., raw=True)` → `Book.raw`)
- [x] Lookup: add CiNii Books as an optional source
- [x] CLI: `hondana fold --explain` showing each step's output (`fold_steps()` in the API)
- [x] Type hints pass `mypy --strict` (checked in CI)
- [x] Publish to PyPI (trusted publishing via GitHub Actions)
- [x] Docs: a short "why not just NFKC?" section with examples (docs/why-not-nfkc.md)

## Next batch

- [x] Add 20 more kyujitai → shinjitai pairs common in names and places (澤→沢, 廣→広 …)
- [x] `fold()`: opt-in itaiji folding (髙→高, 﨑→崎 …)
- [x] `fold()`: opt-in unification of long-vowel marks, tildes and dash variants (`dashes=True`)
- [x] `fold()`: katakana ⇄ hiragana as its own option (`kana="hira"|"kata"|False`)
- [x] ISBN: hyphenation for English-language groups (978-0, 978-1)
- [x] ISBN: hyphenation for 978-7 and 978-986 / 978-957
- [x] ISBN: `to_isbn10()` / `to_isbn13()` conversion with check-digit validation
- [x] Lookup: merge results across sources, filling missing fields
- [x] Lookup: batch lookup for many ISBNs with built-in rate limiting
- [x] CLI: `hondana isbn` — find, validate and hyphenate ISBNs in text
- [x] CLI: `hondana lookup` with JSON or table output
- [x] Docs: practical recipes (cleaning a book list, reference lists in papers) — docs/recipes.md, examples run in tests/test_docs.py

## Batch 3 (toward 0.3.0)

Research existing tools first (bibtex/CSL libraries, isbnlib range data) before building.

- [x] Export: `Book` → BibTeX, RIS, CSL-JSON; CLI `hondana lookup --format bibtex|ris|csl`
- [x] CLI: `hondana dedupe books.csv` — dedupe by ISBN or folded title + author, report duplicate groups
- [x] ISBN: generate hyphenation ranges from the ISBN International RangeMessage.xml (covers 978-3, 978-2, 978-89, 979-…), with an update script
- [x] Lookup: search by title / author without ISBN (NDL Search, Open Library), results ranked with `fold()`
- [x] openBD: parse Japanese C-code and NDC into optional `Book` fields
- [x] Release 0.3.0 (GitHub Release → PyPI)

## Batch 4 (approved 2026-11-16)

The next slice after 0.3.0, approved for implementation one item at a time (a
release still needs a separate OK). The list stays inside what
hondana already does — folding, ISBN, lookup, export — and reuses data we already
fetch or tables that are publicly documented. Existing tools were checked first
so we do not grow a citeproc, a full BibTeX parser, or a holdings search.

- [x] Decode the Japanese C-code (`Book.ccode`, already parsed from openBD) into
      the four published fields of the 日本図書コード (販売対象 / 発行形態 / 内容 /
      内容細目), as a small bundled table. Show the labels in the CLI and on `Book`.
      — `decode_ccode()`, `Book.ccode_info`, `ccode_labels` in `to_dict()`, CLI
      `hondana ccode`; table from the Japan ISBN Agency 利用の手引き 2025 (p. 24).
- [x] NDC class *labels* for the 10 main classes only (0 総記 … 9 文学). The full
      NDC schedules are copyrighted by the Japan Library Association, so this
      would not bundle divisions or the complete outline. — `ndc_class()`,
      `Book.ndc_info`, `ndc_class` in `to_dict()`, CLI `hondana ndc`; labels from
      the JLA's public NDC page (新訂10版 第1次区分表).
- [x] Surface the cover URL that openBD already returns (`summary.cover`) as
      `Book.cover`. Do not download the image. — already filled (https) since 0.1;
      now covered by a test and documented.
- [x] Import the formats we already export: `from_bibtex` / `from_ris` / `from_csl`
      (and CLI) for the fields hondana itself writes. Stay zero-dependency; a
      conservative subset, not a general BibTeX implementation (bibtexparser /
      rispy already exist for the general case). — `hondana.reimport`:
      `loads()` (format guessed) and the three readers; CLI `hondana convert`;
      `dumps(loads(text))` round-trips our own exports (tested).
- [x] Optional Japan Search (ジャパンサーチ) source for `search()` / `lookup()`,
      after checking the API terms. Complements NDL; no holdings / Calil.
      Terms checked 2026-11-26; user chose full integration, per database.
      - [x] Client + per-database terms (`hondana.jpsearch`): `apiType` ng and
            no-reuse terms always skipped, `restricted` only on request minus
            `guionly` fields, licences classified (CC0 / CC BY / … / custom),
            `Policy(accept, allow, deny, restricted)`, credit line per record
            in the site-policy format; docs/japan-search.md.
      - [x] Wire into `search(sources=(..., "jpsearch"))`, keeping licence and
            attribution on the result — new optional `Book.licence` /
            `Book.attribution` (only in `to_dict()` when set),
            `jpsearch_policy`, `on_skip`; opt-in, default sources unchanged.
      - [x] CLI (`hondana search --source jpsearch`, credit lines in output) —
            repeatable `--source`, `--jp-restricted`, `--jp-allow`,
            `--jp-deny`, `--jp-accept`; 出典 / Sources block under the table,
            credit lines on stderr for BibTeX / RIS / CSL, skips on stderr.
      - [x] `lookup()`: keyword search on an ISBN is fuzzy, so only if an exact
            route exists (check the SPARQL endpoint first); otherwise document
            that ISBN lookup stays with openBD / NDL. — exact route found:
            `schema:identifier` "ISBN:…" (10/13 digits, with/without hyphens)
            via SPARQL; `JapanSearch.lookup()`, `isbn_literals()`,
            `lookup(order=(..., "jpsearch"))`, `hondana lookup --source`.
- [x] Exports carry the Japan Search licence and 出典 credit line (BibTeX
      `copyright` / `note`, RIS `N1`, CSL `license` / `note`); `loads()`
      round-trips them; records without a credit export as before. The CLI
      no longer reprints credits on stderr for these formats.
- [x] When hyphenating an ISBN, also print the registration-group name (Japan,
      English-language, …). The official RangeMessage table we already ship
      has the group data. — `registration_group()`, `hondana isbn --group`,
      `group` / `group_name` in `--json`; names generated by the update script.
- [x] Release 0.4.0 (GitHub Release → PyPI)

Citation *formatting* (APA, Chicago, …) should stay a recipe that pipes
CSL-JSON to pandoc or citeproc, not a new formatter in this library.


## Batch 13 (proposal — awaiting user approval)

Drafted 2026-12-22, after Batch 12 was merged in #39 (missing fields
from the extra NDL request, and language from openBD). Not approved.
Same theme as Batches 5–12: use what the sources already send; no new
sources, no new requests, no release without its own OK. Checked
against live openBD and NDL SRU / OpenSearch records on 2026-12-22
(Google Books answered 429). Batch 12 is on main but unreleased; a
release still needs its own OK.

- [ ] **NDC from NDL.** `Book.ndc` is filled only from openBD
      `hanmoto.ndccode`. NDL already sends the class mark on the
      record `lookup()` / `search()` fetch: SRU `dc:subject` with
      datatype `NDC8` (`913.6` for 9784101010021 倫敦塔・幻影の盾,
      checked live) and OpenSearch `dc:subject` `dcndl:NDC9` /
      `NDC8` (same ISBN) or `NDC10` (fixture
      `ndl_opensearch_9784004319948.xml`: `361.234`). openBD of
      9784101010021 has no `ndccode`, and that record already has
      roles so default `lookup()` does not ask NDL; `merge=True`,
      `order=("ndl",)`, and the extra NDL request Batch 12 already
      makes would then fill `ndc`. Prefer NDC10, else NDC9, else
      NDC8, and keep openBD’s mark when it is already set. Labels
      stay the ten main classes `ndc_class()` already ships.
- [ ] **Size from openBD Measure.** `Book.size` is NDL’s `21cm`.
      openBD sometimes sends ONIX `DescriptiveDetail.Measure` with
      `MeasureType` 01 (height) and `MeasureUnitCode` `mm`: live
      9784101010021 has `150` `mm`. That record has roles and
      Language, so default `lookup()` never asks NDL and `size`
      stays empty, even though openBD also sent `Extent` 307 pages.
      Fill `Book.size` from that height when NDL has not already
      set it. Open question: keep `150mm` as written, or write
      `15cm` to match NDL (NDL’s own size for this ISBN is `16cm`,
      a different printing or rounding). JSON / CSL `dimensions`
      only, as `size` is today.
- [ ] **Subtitle reading from openBD.** Batch 9 keeps the ONIX
      subtitle, and Batch 5 keeps the main title’s `collationkey`
      as `Book.title_reading`. The subtitle’s own `collationkey` is
      dropped: live 9784480076441 女の氏名誕生 has
      `ジンメイヘノコダワリハイカニシテウマレタノカ`. NDL’s
      `dcndl:titleTranscription` already includes the subtitle
      reading after ` : `. Keep the openBD subtitle reading for
      JSON / sorting, like `series_reading`; no citation format
      has a field for it. `split_subtitle=False` would leave it
      empty, as it does `Book.subtitle`.

Out of scope as before: citation formatting (pandoc / citeproc), Calil
holdings, general BibTeX / RIS parsing, ISSN, new metadata sources.


## Batch 12 (approved 2026-12-20, not released yet)

Drafted 2026-12-20, after Batch 11 was merged in #38 (openBD format /
description / toc, and the entry type kept by `loads()`), and approved
the same day with the decisions noted on each item. Same theme as
Batches 5–11: use what the sources already send; no new sources, no new
requests, no release without its own OK. Checked against live openBD and
NDL SRU records on 2026-12-20 (Google Books answered 429). Batch 11 is
on main but unreleased; a release still needs its own OK.

- [x] **Keep NDL fields from the extra request `lookup()` already makes.**
      When openBD has no contributor roles, or lists a translator but no
      original title, default `lookup()` already asks NDL once. Live:
      9784873115658 comes back `openBD+NDL`, and 9784003101018 likewise,
      but `language`, `publisher_place`, `extent` / `pages` / `size` and
      JP番号 / NDLBibID stay empty. The NDL record already in hand has
      them (9784873115658: `ja`, `東京`, `237p ; 21cm`, JP番号 22133671).
      Fill those missing fields from that same response; still no extra
      request. JSON / table output could then show JP番号 without
      `merge=True`. (Done. Decided: fill **every** missing field NDL
      sent, not only citation / identifier fields. The first source keeps
      every field it already filled. `split_subtitle=False` still clears
      `Book.subtitle`. A subtitle from NDL is kept only when it belongs
      to the title in use.)
- [x] **Language from openBD.** ONIX `DescriptiveDetail.Language` with
      `LanguageRole` 01 (`LanguageCode` `jpn`) is already in the openBD
      record `lookup()` asks first. Live: 9784480076441, 9784065136225,
      9784101010021 and 9784480429124 have it; older records such as
      9784003101018 do not. 9784480076441 never asks NDL (openBD already
      has roles), so default lookup leaves `Book.language` empty even
      though openBD sent `jpn`. Map it with the existing `language_tag()`
      (`jpn` → `ja`). (Done. Decided: LanguageRole 01 fills
      `Book.language`, and LanguageRole 02 fills `Book.original_language`
      when that field is still empty.)

Out of scope as before: citation formatting (pandoc / citeproc), Calil
holdings, general BibTeX / RIS parsing, ISSN, new metadata sources.


## Batch 11 (approved 2026-12-16, merged, not released yet)

Drafted 2026-12-16, after #35 (BibTeX `number` of an `@article` /
`@techreport` is no longer read as a series number), and approved the same day
after the 0.7.0 release, with the decisions noted on each item. Same theme as
Batches 5–10: use what the sources and files already give; no new sources, no
new requests, no release without its own OK. Checked against live openBD
records on 2026-12-16 (one request, six ISBNs; NDL not asked).

- [x] **Book format (判型) from openBD.** NDL gives the size as a measure
      (`18cm`), openBD gives the format: ONIX `ProductFormDetail` (JPO code
      list 175: B108 A5, B109 B5, B110 B6, B111 文庫, B112 新書, B119 四六判 …;
      live: 9784480076441 → B112, 9784065136225 → B108) and
      `hanmoto.hankeidokuji` (`新書判` for 9784004319948, whose ONIX has no
      code). (Done. Decided: a new `Book.format` field, not `size`. The code
      becomes a short name — `A5`, `新書`, `四六判` …; a code without a Japanese
      format name stays as the code; `hankeidokuji` is used as written when ONIX
      has no code. JSON only.)
- [x] **Description and table of contents from openBD.** ONIX
      `CollateralDetail.TextContent`: TextType 02 (short description), 03
      (description), 04 (table of contents); 9784480076441 has all three,
      the other five ISBNs in the sample none. Kept as `Book.description` /
      `Book.toc` in JSON. (Done. Decided: the description is also exported as
      CSL `abstract` and BibTeX / biblatex `abstract`; RIS gets it as `AB`, on
      one line. `loads()` reads `abstract` and RIS `AB` / `N2` back. The table of
      contents stays JSON only. `description` is TextType 03, else 02, preferring
      `ContentAudience` 00.)
- [x] **Keep the entry type when reading files back.** `loads()` read every
      BibTeX / RIS / CSL record as a book: a BibTeX `@article` or CSL
      `article-journal` came back as a book with the journal dropped, and a
      RIS `JOUR` record with the journal (`T2`) as its series. #35 fixed only
      the BibTeX `number` part. (Done. Decided: keep the type and the journal
      name and write them back unchanged, rather than skip non-books. New
      `Book.kind`, default `book`, holds the type as written; `Book.journal`
      the journal. Book output is unchanged.)

Batches 8, 9 and 10, #29, #32 and #35 were released as 0.7.0 (2026-12-16).

## Batch 10 (approved 2026-12-14 and released as 0.7.0)

Drafted and approved 2026-12-14 (all three items). Drafted after #32 (openBD's series number no longer exported as the
volume). Same theme as Batches 5–9: use what the sources already send; no new
sources, no new requests, no release without its own OK. Checked against live
openBD and NDL OpenSearch records on 2026-12-14 (NDL SRU answered 429).

- [x] **Series number as its own field.** Both sources give a number inside the
      series: NDL `dcndl:seriesTitle` `岩波新書 新赤版 ; 1994`, openBD ONIX
      `Collection` `PartNumber` (`1994`, ハヤカワ文庫 SF `2014`, 新潮文庫
      `む-5-29`, 文春文庫 `な31-3`). Since #32 both end up as one string,
      `series ; number`. Split the ISBD ` ; ` part into `Book.series_number`
      and export CSL `collection-number`, BibTeX / biblatex `number` (next to
      `series`); RIS has no tag for it, so `T2` keeps the joined string.
      `loads()` reads them back. Open question: should `Book.series` then be
      the name only (`岩波新書 新赤版`, cleaner, but a visible change since
      0.6.0) or stay joined, with the name in a new field?
      (Done. Decided: `Book.series` stays joined with the number, as since
      #32; `Book.series_number` additionally holds the number only. RIS `T2`
      keeps the joined string; `loads()` reads BibTeX `number` and CSL
      `collection-number` back, joins a number into a name-only series, and
      reads the number back from the RIS `T2` string.)
- [x] **Pages from NDL OpenSearch.** `search()` falls back to OpenSearch
      when SRU fails (SRU answered 429 again today), and those results have no
      `extent` / `pages`, although OpenSearch sends `dc:extent` (`283p` for
      9784004319948). Read it with the same rule (plain `Np` → `pages`). OpenSearch has no size and its
      `dcndl:publicationPlace` is a country code (`JP`), so place stays
      SRU-only. (Done; `extent` and `pages` from `dc:extent`, `size` only
      if the extent writes one. The fallback hits also get `series_number`
      and `series_reading`.)
- [x] **Series reading.** NDL sends `dcndl:seriesTitleTranscription`
      (`イワナミ シンショ シンアカバン ; 1994`). Keep it as
      `Book.series_reading` for sorting and JSON, like `title_reading`; no
      standard export field, so not in BibTeX / RIS / CSL. (Done; SRU keeps
      it as `dcndl:transcription` inside `dcndl:seriesTitle`. New
      `Book.sort_key("series")` sorts by it, then by the series number as a
      number.)

Batches 8, 9 and 10, #29 (Open Library year), #32 and #35 were released as
0.7.0 (2026-12-16).

- [x] Release 0.7.0 (GitHub Release → PyPI)

## Batch 9 (approved 2026-12-12 and released as 0.7.0)

Drafted and approved 2026-12-12 (all four items). Batch 8 added pages, size, place and subtitle, but only
NDL SRU fills them, and `lookup()` asks openBD first, so most lookups still
come back without them. This batch reads the same fields from the sources we
already call; no new sources, no new requests, no release without its own OK.
Checked against live openBD and Open Library records on 2026-12-12.

- [x] **openBD subtitle.** Two forms seen live: the ONIX
      `TitleElement.Subtitle` (9784480076441 女の氏名誕生 → 人名へのこだわりは
      いかにして生まれたのか, with a `collationkey` reading) and summary titles
      already written in the ISBD ` : ` form (9784873115658 リーダブルコード,
      9784004319948 社会学の新地平 : ウェーバーからルーマンへ). Fill
      `Book.subtitle` from either; for the ONIX form also write `title` as
      `main : sub` so `main_title` and the exports behave as for NDL. Same
      `split_subtitle=False` opt-out. (Done. Decided: the ONIX subtitle is
      joined into `title`, as NDL's is; `title` is the same with the opt-out,
      only `subtitle` is left empty. An ISBD summary title is not joined
      twice.)
- [x] **openBD page count.** ONIX `DescriptiveDetail.Extent` with
      `ExtentType` 11 (main content) and `ExtentUnit` 03 (pages) → `Book.pages`
      (9784480076441: 368). Present only on some publisher-supplied records;
      the other four records checked had none. `extent` stays empty (it is
      NDL's own wording). (Done.)
- [x] **Open Library pages and place.** The Books API (`jscmd=data`) we
      already call sends `pagination` (`x, 190 p.`), sometimes
      `number_of_pages`, and `publish_places` (`Sebastopol, Calif.`); all
      dropped today. Map them to `extent`, `pages` (only `number_of_pages` or a
      plain `N p.`) and `publisher_place`. (Done; the first of
      `publish_places`.)
- [x] **Google Books page count and subtitle.** `volumeInfo.pageCount` →
      `pages`, `volumeInfo.subtitle` → `Book.subtitle` (the title is already
      joined with `：`). Both are documented fields; not checked live today
      (the unauthenticated API returned no items). (Done from fixtures. The
      `：`-joined title splits for `main_title` and the exports; CSL `loads()`
      reads it back too.)

`lookup(merge=True)` already fills missing fields from later sources, so these
also help merged results. Out of scope as before: citation formatting
(pandoc / citeproc), Calil holdings, general BibTeX / RIS parsing, ISSN, new
metadata sources.

## Batch 8 (approved 2026-12-05 and released as 0.7.0)

Drafted 2026-12-05 after 0.6.0 and approved the same day (all four items,
subtitle splitting on by default). Same theme as Batches 5–7: use what the
sources already send, for people who cite Japanese books; no new sources, no
release without its own OK. Checked against a live NDL SRU record
(9784873115658 リーダブルコード) and two SRU title + creator queries.

- [x] **Pages and size.** NDL sends `dcterms:extent` (`237p ; 21cm`); we drop
      it. Keep the raw string as `Book.extent` and a page count
      `Book.pages` only when it is a plain `Np` (leave `xii, 237p` and
      multi-volume sets as extent only). Export CSL `number-of-pages`,
      biblatex `pagetotal`; `loads()` reads them back. (Done; also
      `Book.size` → CSL `dimensions`.) SIST 02 and many
      Japanese reading lists give ページ数 and 大きさ.
- [x] **Place of publication.** NDL puts it inside the publisher
      (`foaf:Agent` / `dcndl:location` 東京). Add `Book.publisher_place`
      (first publisher's place) and export CSL `publisher-place`, BibTeX
      `address` / biblatex `location`, RIS `CY`. Chicago and SIST 02 both
      want 出版地. Co-published books (オライリー・ジャパン / オーム社) keep
      the first publisher's place. (Done.)
- [x] **Subtitle.** NDL titles use the ISBD ` : ` separator
      (`リーダブルコード : より良いコードを書くための…`). Split only that
      form into `Book.subtitle`; export biblatex `title` + `subtitle` and
      CSL `title-short` (main title), keep the full CSL `title`. Decided: on by
      default, `split_subtitle=False` / `--no-split-subtitle` to opt out; other
      sources stay unsplit. (Done.)
- [x] **Search: exact main title first.** For 吾輩は猫である / 夏目 the SRU
      window is full of anthologies that merely contain the title
      (「赤い実 : ほか」…); `mediatype="books"` barely helps (790 → 756 hits,
      checked live). Rank records whose main title (before ` : `) equals the
      query after `fold()` above partial matches inside the window we
      already fetch. (Done; the order is full title, main title, starts with,
      contains.) CQL `title exact "…"` was not adopted: the local ranking needs
      no extra request, and NDL answered 429 while it was probed.

Still out of scope: citation formatting (pandoc / citeproc), Calil
holdings, general BibTeX / RIS parsing, ISSN, new metadata sources.

## Batch 7 (approved 2026-12-03 and released as 0.6.0)

Drafted 2026-12-03 after Batch 6 and #19 and approved as written the same
day (all four items, in the order below). Released as 0.6.0 together with
Batch 6. Same theme: get what the sources already send
right for people who cite Japanese books; no new sources. Checked against live NDL SRU responses
(9784915512377 ハリー・ポッターと賢者の石, 9784873115658 リーダブルコード) and
one SRU title + creator query.

- [x] **Original title of translations.** NDL sends
      `dcterms:description` 「原タイトル: Harry Potter and the philosopher's
      stone」, `dcndl:alternative` and `dcndl:originalLanguage` (`eng`); we
      drop them (done: only the note is used, `alternative` can be any other
      title form; RIS has no tag). Add `Book.original_title` / `original_language` and export
      CSL `original-title`, biblatex `origtitle` / `origlanguage`;
      `loads()` reads them back. Many Japanese style guides want 原著名 for
      translated books.
- [x] **NDL title search through SRU.** Done, with one change to the plan: SRU
      has no relevance order (default: by title), so a window of 50–100
      records is ranked locally with `fold()` and OpenSearch stays as the
      fallback when SRU fails. `search()` used OpenSearch,
      so search results lacked `language` and miss what #18 and #19 fixed for
      ISBN lookups (all 責任表示, readings per person). SRU answers
      `title="…" AND creator="…"` (checked: 790 hits for 吾輩は猫である /
      夏目, so ranking and `limit` stay as they are). One dcndl parser for
      both paths.
- [x] **Readings per person.** openBD and NDL often read the translator but
      not the author (Rowling has no reading, 松岡佑子 does), so today
      `author_reading` is a shorter list that cannot be matched to names and
      #19 has to drop it from BibTeX. Keep which person each reading belongs
      to (ONIX `Contributor`, SRU `foaf:Agent`), so `sort_key()` and the
      `yomi` / `sortname` exports can use the readings that are there.
- [x] **Be polite on HTTP 429.** (Done with a fixed 3 s wait: NDL's 429 has no
      `Retry-After`, and `fetch` cannot return headers.) NDL answered 429 to a few quick requests
      while checking this batch; today that source is just skipped and the
      book may come back empty. Retry once after `Retry-After` (capped, e.g.
      10 s; off with `retry=False`), and say so in `on_error`. `lookup_many`
      keeps its `rate`.

- [x] Release 0.6.0 (GitHub Release → PyPI)

Still out of scope: citation formatting (pandoc / citeproc), Calil
holdings, general BibTeX / RIS parsing, ISSN, new metadata sources.

## Batch 6 (approved 2026-12-01 and released as 0.6.0)

Drafted 2026-12-01 and approved as written the same day; items are done in
the order below. Released as 0.6.0 together with Batch 7. Python 3.9 stays in CI
(the current minimum after #11). Same theme as Batch 5: use what the sources
already send and help people who cite Japanese books, no new metadata sources.
Checked against a live NDL SRU response (JP番号 90035836, 吾輩は猫である).

- [x] **Readings into BibTeX.** Batch 5 keeps `title_reading` /
      `author_reading` but no export uses them. pBibTeX styles such as
      jplain sort Japanese entries by a `yomi` field, biblatex by `sortname`
      / `sorttitle`. Opt-in `to_bibtex(..., readings="yomi"|"biblatex")`,
      default output unchanged; read back by `loads()`.
- [x] **Language.** NDL sends `dcterms:language` (`jpn`, ISO 639-2) and
      Google Books `language`; we drop both. Add `Book.language` (BCP 47,
      `ja`) and export CSL `language`, biblatex `langid`, RIS `LA`. pandoc's
      citeproc only title-cases titles whose language is English or unset,
      so this also keeps English titles in a mixed list styled right.
- [x] **Look up books without an ISBN.** Pre-1981 books often have only
      JP番号 / NDLBibID / NCID, which 0.5.0 now returns. NDL SRU answers
      `jpno="90035836"` directly (checked); NCID via CiNii (check the API and
      the appid rule first). `lookup_id(jpno=… | ndl_bibid=… | ncid=…)` and
      `hondana lookup --jpno …`, returning the same `Book`.
- [x] **Docs: where covers come from now.** NDL Search ended its cover image
      API on 2026-03-31 and openBD covers are much sparser since 2023;
      hondana never used the NDL one, but say plainly which sources can fill
      `Book.cover` and that a missing cover is not an error.

Still out of scope: citation formatting (pandoc / citeproc), Calil
holdings, general BibTeX / RIS parsing, ISSN, new metadata sources.

## Batch 5 (approved and released as 0.5.0, 2026-11-29)

Drafted 2026-11-29 after 0.4.0 and approved as written the same day; items are
done in the order below, the name fix first. Released as 0.5.0. The theme is getting the book
data we *already fetch* right in exports, instead of adding sources. Checked
against real openBD / NDL Search responses (9784101010014 on both,
9784915512377 on openBD).

- [x] **Authority-form names (a bug today).** openBD and NDL often give names
      as `夏目,漱石,1867-1916` or several in one string
      (`Rowling,J.K,1965- 松岡,佑子`). `split_authors()` keeps each as one
      name, so BibTeX gets `author = {夏目,漱石,1867-1916}` (BibTeX reads the
      last part as the given name) and CSL a literal with the dates. Parse
      the authority form: drop life dates, split space-separated entries,
      `姓, 名` → CSL family / given for CJK and Western names alike.
      nameparser and bibtexparser only know Western / BibTeX name syntax, so
      this would be a small table-free parser of our own.
- [x] **Contributor roles.** NDL `dc:creator` carries role words (著, 作, 訳,
      編, 監修, 絵 …), but today a translator is exported as an author. Keep
      `(name, role)` pairs on `Book` and map them: CSL `translator` /
      `editor` / `illustrator`, BibTeX `editor` (and biblatex `translator`),
      RIS secondary-author tags. `author` stays a plain string for
      compatibility. openBD's ONIX `ContributorRole` is often empty, so roles
      come from the role words when present.
- [x] **Readings from the source, not guessed.** NDL returns
      `dcndl:titleTranscription` / `creatorTranscription`, openBD's ONIX
      `collationkey`. Expose them (`Book.title_reading`, `author_reading`) and
      add a `sort_key()` for 五十音順 lists that uses them with `fold()`.
      No reading generation: pykakasi / cutlet / SudachiPy already do that,
      need dictionaries and guess personal names badly.
- [x] **Series, volume, edition.** openBD `summary.series` / `volume`, NDL
      `dcndl:seriesTitle` / `dcndl:volume` / `dcndl:edition` → `Book` fields;
      exported as BibTeX `series` / `volume` / `edition`, CSL
      `collection-title` / `volume` / `edition`, RIS `T2` / `VL` / `ET`, and
      read back by `loads()`. Bunko and shinsho citations usually need the
      series.
- [x] **Month precision.** NDL `dcterms:issued` is often `2003.6`, openBD
      `pubdate` `200306`. Keep `year` as it is and add `issued` (`2003-06`)
      for CSL `date-parts`, BibTeX `month` and RIS `DA`.
- [x] **Library identifiers we already receive.** NDL responses include
      JP番号 (`dcndl:JPNO`), `NDLBibID` and NCID (`NIIBibID`); CiNii gives NCID.
      Keep them in `to_dict()` / `--json` and the table output; exports only
      where a standard field exists (none for JP番号, so not forced in).

- [x] Release 0.5.0 (GitHub Release → PyPI)

Still out of scope: citation *formatting* (pipe CSL-JSON to pandoc /
citeproc), holdings or availability (Calil), a general BibTeX / RIS parser
(bibtexparser, rispy), ISSN handling (python-stdnum), new metadata sources.
