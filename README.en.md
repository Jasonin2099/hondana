# hondana 本棚

[中文](README.md) · [日本語](README.ja.md)

Small, dependency-free Python helpers for matching Japanese / CJK book metadata.

If you've built book search you've seen it: the user types `图书馆`, the record says `圖書館`; someone types `ﾊﾘｰ ﾎﾟｯﾀｰ`, the title is `ハリー・ポッター`. hondana folds these into one comparison key. It also ships a tiny ISBN lookup that falls back openBD → NDL Search → Google Books → Open Library.

> The character tables cover many common titles and names, but they are not complete. Further pairs are welcome.

## Install

```bash
pip install hondana-ja
# or: pip install git+https://github.com/Jasonin2099/hondana
```

## Use

```python
from hondana import fold, to_isbn13, hyphenate, registration_group, decode_ccode, ndc_class, lookup, lookup_id, lookup_many, search, dedupe, to_bibtex, to_ris, to_csl, loads

fold("圖書館") == fold("图书馆") == fold("図書館")   # True
fold("ﾊﾘｰ・ﾎﾟｯﾀｰ") == fold("はりー ぽったー")         # True
to_isbn13("4-00-310101-4")                           # '9784003101018'
hyphenate("9784003101018")                           # '978-4-00-310101-8' (from the official ISBN range message, including 978-2/3/89 and 979-…; refresh with scripts/update_isbn_ranges.py)
registration_group("9784003101018")                  # ('978-4', 'Japan') (group name from the same range message)
decode_ccode("C0093")                                 # CCode(code='0093', audience='一般', form='単行本', subject='文学', detail='日本文学、小説・物語')
ndc_class("913.6")                                    # NdcClass(code='913.6', main='9', label='文学', label_en='Literature') (ten main classes only)

book = lookup("9784003101018")                       # hits the network; None if nobody knows it
book = lookup("9784003101018", merge=True)           # fill missing fields from later sources
books = lookup_many(["978…", "978…"], rate=0.5)      # batch; rate = min seconds between lookups
print(book.title, book.source, book.ccode, book.ndc)  # C-code / NDC from openBD, empty if absent
print(book.ccode_info, book.ndc_info, book.cover)  # decoded C-code (ccode_labels in to_dict()); NDC main class (ndc_class in to_dict()); cover URL from openBD / Google Books / Open Library, often empty; never downloaded
hits = search("吾輩は猫である")                  # no ISBN: NDL Search + Open Library, ranked with fold()
print(to_bibtex(book))   # or to_ris(book), to_csl(book); also book.to_bibtex()
books = loads(open("list.bib", encoding="utf-8").read())  # read back hondana's own BibTeX / RIS / CSL-JSON (format guessed; includes licence and credit line when present; not a general parser)
```

CLI: `python -m hondana fold "ＡＢＣ　入門"` · `fold --explain …` · `isbn 978…` (validate/hyphenate, no network) · `isbn "text with ISBN…"` · `isbn --group 978…` (adds the registration-group name, tab-separated; `--json` has `group` / `group_name`) · `ccode C0093 3055` (decode Japanese C-codes, no network) · `ndc 913.6 007` (main class of an NDC mark, 0 総記 … 9 文学, no network) · `lookup 978…` · `lookup --merge --format table 978… 978…` · `lookup --format bibtex 978…` (also `ris` / `csl`) · `isbn --find < paper.txt | lookup` (ISBNs from stdin, 0.5 s between lookups by default, `--rate` to change) · `search "吾輩は猫である"` (title/author search; also `--title` / `--author`; `--source jpsearch` adds Japan Search, filtered per database, with credit lines under the table; `lookup --source …` too) · `dedupe books.csv` (duplicate groups by ISBN or folded title + author; `--unique clean.csv` writes the first spelling of each) · `convert list.ris --to bibtex` (reads back BibTeX / RIS / CSL-JSON that hondana wrote; JSON by default, `--from` to force the input format)

## What `fold()` does

1. NFKC (full-width ASCII → half, half-width kana → full)
2. kyujitai / traditional / simplified → shinjitai (small table in `_tables.py`)
3. katakana → hiragana, drop the long-vowel mark `ー` (opt-in: `small_kana=True` also folds ぁ→あ, っ→つ; `iteration_marks="expand"`/`"drop"` handles 々 ゝ ゞ; `itaiji=True` folds variant kanji common in names, 髙→高, 﨑→崎; `dashes=True` unifies long-vowel marks, tildes and dash variants, コ─ヒ─→コーヒー)
4. casefold, drop spaces, punctuation and 「」『』 brackets

Every step can be switched off (`fold(s, kana=False)` etc.). Simplified characters that are a *different* everyday Japanese character (机 vs 機, 干, 后, 叶) are left out on purpose.

Why not just NFKC? See [docs/why-not-nfkc.md](docs/why-not-nfkc.md).

Recipes (cleaning and de-duplicating a book list, searching a catalogue the way people type, checking the ISBNs in a reference list, filling in missing metadata, shell pipelines): [docs/recipes.md](docs/recipes.md). Every example there is run by the test suite.

## ISBN lookup

Each source is tried independently, so one timeout doesn't skip the rest. `merge=True` queries every source in `order` and fills missing fields (first non-empty wins; `source` becomes e.g. `openBD+NDL`). When the first source (usually openBD) has no contributor roles, or lists a translator but no original title, `lookup()` makes one extra request to NDL and fills every field still empty from that response (roles, so 角征典 of リーダブルコード is a translator, not an author; also language, place, extent, identifiers). Fields the first source already filled are kept. If NDL fails, the first source's record is kept. Omit `"ndl"` from `order` to skip this. `lookup_many()` looks up many ISBNs in order; `rate` sets the minimum seconds between lookups. Pass your own `fetch(url, params, timeout) -> (status, text)` to use another HTTP client, add caching, or stub the network in tests. `cached(fetch, ttl=3600)` wraps any fetch with an in-memory TTL cache: `lookup(isbn, fetch=cached())`. When openBD includes classification, `Book.ccode` (Japanese C-code, without a leading C) and `Book.ndc` are filled in. `decode_ccode()` / `Book.ccode_info` turn the C-code into its audience / form / subject / detail labels, following the 分類記号一覧表 in the Japan ISBN Agency's 利用の手引き 2025 edition (p. 24); blank (reserved) cells decode with an empty `detail`. The C-code is the publisher's shelving hint, not a library classification. `ndc_class()` / `Book.ndc_info` label an NDC mark with its main class only — the ten first-digit classes (0 総記 General works … 9 文学 Literature, as the Japan Library Association lists them on its public NDC page); it accepts `913.6`, full-width digits and prefixes such as `NDC10:`. The NDC schedules are copyrighted by the Japan Library Association, so nothing below the main classes is bundled. ISBN lookups at NDL use SRU (not OpenSearch), so `Book.language` is filled in. openBD ONIX `Language` fills it too: `LanguageRole` 01 is `Book.language` and 02 is `Book.original_language` (`jpn` → `ja`). Title/author `search()` asks NDL through SRU too, so hits carry the same fields (language, every 責任表示, original title); SRU has no relevance order, so a window of up to 100 records is ranked with `fold()` here, and OpenSearch is only the fallback when SRU fails (timeout, HTTP 429, 5xx); those fallback hits also get `extent` / `pages` from OpenSearch's `dc:extent`. NDL answers HTTP 429 when too many requests run at once; `lookup()`, `lookup_id()`, `lookup_many()` and `search()` repeat such an NDL request once after 3 s (other sources are not retried) and tell `on_error` with a `RateLimited` before waiting and again if the retry is refused too; `retry=False` / `--no-retry` turns it off. `Book.person_readings` says whose reading is whose (NDL and openBD often read only some of the people), so `sort_key("author")` and BibTeX `yomi` / `sortname` use the author's own reading and are written whenever every author has one; `Book.reading_of(name)` looks one up, and `author_reading` is unchanged. For translated works, NDL's 「原タイトル」 note is read into `Book.original_title` (and `original_language`, e.g. `en`); it is exported as biblatex `origtitle` / `origlanguage` and CSL `original-title` (RIS has no tag for it) and read back by `loads()`. Default `lookup()` asks NDL once for it when the first source lists a translator but no original title. When you already have a JP番号, NDLBibID or NCID (common on pre-1981 Japanese books) and no ISBN, `lookup_id(jpno=…)` — or `ndl_bibid=` / `ncid=`, exactly one — queries NDL SRU or CiNii Books and returns the same `Book`. From the shell: `hondana lookup --jpno 90035836`. NDL SRU records also give `Book.extent` / `pages` / `size` (`237p ; 21cm`; `pages` only for a plain `Np`), `Book.publisher_place` (the first publisher's 出版地) and `Book.subtitle` (the part after NDL's ` : `; `title` stays whole, see `Book.main_title`). BibTeX gets `pagetotal`, `address` and `title` + `subtitle`, CSL `number-of-pages`, `dimensions`, `publisher-place` and `title-short`, RIS `CY`. Subtitle splitting is on by default; `split_subtitle=False` / `--no-split-subtitle` turns it off (classic BibTeX styles ignore `subtitle`). `search()` ranks a title equal to the query first, then one whose main title before ` : ` equals it. The sources that answer an ISBN lookup first fill these fields too, so a default `lookup()` carries them more often: openBD gives `Book.pages` (ONIX main-content page count, when the publisher supplied one) and `Book.subtitle` (the ONIX subtitle is joined into `title` as `main : sub`, as NDL writes it; a summary title already in that form is split as is); Open Library gives `Book.extent` (its `pagination` as written), `Book.pages` (`number_of_pages` or a plain `N p.`) and `Book.publisher_place`; Google Books gives `Book.pages` and `Book.subtitle` (its `title` already joins the subtitle with `：`). `split_subtitle=False` applies to all of them; `title` is the same either way. With `merge=True` a later source's subtitle is kept only when its title is the one used.

`Book.cover` is the cover-image URL the source already sent; hondana never downloads the image. The sources that can fill it are openBD, Google Books and Open Library. openBD covers have been much sparser since 2023. NDL Search ended its cover-image API on 2026-03-31; hondana never used that API. A missing cover is not an error — the field is simply left empty.

Library authority-form names (`夏目,漱石,1867-1916`, several people in one string) are split into people with life dates dropped (`parse_names()`). When a source states roles, `Book.contributors` keeps (name, role) pairs and translators, editors, 監修 and illustrators are exported in their own fields, not as authors. Readings the sources send are kept on `Book.title_reading` / `author_reading`, and `Book.sort_key()` sorts in 五十音順 (no readings are guessed). Also `series` / `volume` / `edition` (plus `series_number`, the number inside the series on its own, exported as BibTeX `number` and CSL `collection-number`, while `series` keeps it joined; and `series_reading`, NDL's reading of the series, used by `sort_key("series")` and included in JSON; openBD also fills `format`, the book format / 判型 (`新書`, `A5` …; JSON only), `description` and `toc`, the publisher's description and table of contents — the description is also exported as `abstract` in BibTeX, CSL and RIS `AB`), `issued` to the month (`2003-06`), and JP番号, NDLBibID and NCID (`jpno` / `ndl_bibid` / `ncid`; JSON and table output only, since none of the three citation formats has a standard field for them).

Japan Search (ジャパンサーチ): `hondana.jpsearch.JapanSearch` searches the national aggregator and applies each database's own terms first — databases that disallow API use or reuse are skipped, partly restricted ones only on request and without their restricted fields, other licences and custom terms only when you opt in, and every record carries its licence and a credit line. Opt-in source for `search(sources=(…, "jpsearch"))` and `lookup(isbn, order=(…, "jpsearch"))` (exact ISBN match via the SPARQL endpoint); its books keep `licence` and `attribution`. Exports write those into the record (BibTeX `copyright` / `note`, RIS `N1`, CSL `license` / `note`); records without a credit line export exactly as before. See [docs/japan-search.md](docs/japan-search.md).

## Tests

`pip install pytest && python -m pytest -q`

Roadmap: [ROADMAP.md](ROADMAP.md) · MIT License
