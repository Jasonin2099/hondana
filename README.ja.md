# hondana 本棚

[中文](README.md) · [English](README.en.md)

日本語／中日の書誌データを「ちゃんと突き合わせる」ための小さな Python ライブラリです。依存ゼロ。

本の検索を作るとよくある話で、利用者は `图书馆` と打つのにデータは `圖書館`、`ﾊﾘｰ ﾎﾟｯﾀｰ` と打っても書名は `ハリー・ポッター`。hondana はこれらを同じ比較用キーにたたみます。ついでに ISBN 検索も入っていて、openBD → 国立国会図書館サーチ → Google Books → Open Library の順に問い合わせます。

> 字表はよく使う字を集めた起点で、書名や人名のかなりをカバーしますが、網羅はしていません。追加の PR を歓迎します。

## インストール

```bash
pip install hondana-ja
# または: pip install git+https://github.com/Jasonin2099/hondana
```

## 使い方

```python
from hondana import fold, to_isbn13, hyphenate, registration_group, decode_ccode, ndc_class, lookup, lookup_id, lookup_many, search, dedupe, to_bibtex, to_ris, to_csl, loads

fold("圖書館") == fold("图书馆") == fold("図書館")   # True
fold("ﾊﾘｰ・ﾎﾟｯﾀｰ") == fold("はりー ぽったー")         # True
to_isbn13("4-00-310101-4")                           # '9784003101018'
hyphenate("9784003101018")                           # '978-4-00-310101-8'（公式の ISBN レンジメッセージに基づく。978-2 / 978-3 / 978-89、979-… も含む。更新は scripts/update_isbn_ranges.py）
registration_group("9784003101018")                  # ('978-4', 'Japan')（同じレンジメッセージの登録グループ名。英語表記）
decode_ccode("C0093")                                 # CCode(code='0093', audience='一般', form='単行本', subject='文学', detail='日本文学、小説・物語')
ndc_class("913.6")                                    # NdcClass(code='913.6', main='9', label='文学', label_en='Literature')（0〜9 の類だけ）

book = lookup("9784003101018")                       # ネットワークに出ます。見つからなければ None
book = lookup("9784003101018", merge=True)           # 欠けた項目を後続ソースで補完
books = lookup_many(["978…", "978…"], rate=0.5)      # まとめて検索。rate は間隔（秒）
print(book.title, book.source, book.ccode, book.ndc)  # ccode / ndc は openBD 由来。無ければ空
print(book.ccode_info, book.ndc_info, book.cover)  # C コードの解読（to_dict() では ccode_labels）。NDC の類（to_dict() では ndc_class）。cover はソースが返す書影 URL（openBD / Google Books / Open Library）。無いこともある。画像はダウンロードしない
hits = search("吾輩は猫である")                  # ISBN なし：NDL サーチと Open Library。fold() で順位付け
print(to_bibtex(book))   # to_ris(book)、to_csl(book)、book.to_bibtex() も可
books = loads(open("list.bib", encoding="utf-8").read())  # hondana が書き出した BibTeX / RIS / CSL-JSON を読み戻す（形式は自動判定。ライセンスと出典表示があればそれも含む。汎用パーサではない）
```

CLI：`fold "ＡＢＣ　入門"` ／ `fold --explain …` ／ `isbn 978…`（検証・ハイフン付け、ネット不要）／ `isbn "文中の ISBN…"` ／ `isbn --group 978…`（登録グループ名をタブ区切りで併記。`--json` では `group` / `group_name`）／ `ccode C0093 3055`（C コードを販売対象・発行形態・内容に解読、ネット不要）／ `ndc 913.6 007`（NDC 分類記号の類、0 総記〜9 文学、ネット不要）／ `lookup 978…` ／ `lookup --merge --format table 978… 978…` ／ `lookup --format bibtex 978…`（`ris` / `csl` も可）／ `isbn --find < paper.txt | lookup`（標準入力から ISBN を読む。間隔は既定 0.5 秒、`--rate` で変更）／ `search "吾輩は猫である"`（書名・著者検索。`--title` / `--author` も可。`--source jpsearch` でジャパンサーチも検索、データベースごとの条件で絞り込み、表の下に出典を表示。`lookup --source …` も同様）／ `dedupe books.csv`（ISBN、または畳んだ書名+著者で重複グループを報告。`--unique clean.csv` で先頭表記を書き出す）／ `convert list.ris --to bibtex`（hondana が書き出した BibTeX / RIS / CSL-JSON を読み戻して別形式に。既定は JSON、`--from` で入力形式を指定）

## `fold()` の中身

1. NFKC（全角英数→半角、半角カナ→全角）
2. 旧字体・繁体字・簡体字 → 新字体（`_tables.py` の小さな表）
3. カタカナ→ひらがな、長音符 `ー` を除去（`small_kana=True` で ぁ→あ、っ→つ も畳む。`iteration_marks="expand"`/`"drop"` で 々 ゝ ゞ を展開・削除。`itaiji=True` で人名に多い異体字 髙→高、﨑→崎 を畳む。`dashes=True` で長音符・波ダッシュ・各種ダッシュを統一、コ─ヒ─→コーヒー）
4. 小文字化、空白・記号・「」『』を除去

各ステップは個別にオフにできます。机／機、干、后、叶 のように日本語では別の字になる簡体字は、別の本を混ぜないようあえて入れていません。

NFKC だけでは足りない理由は [docs/why-not-nfkc.md](docs/why-not-nfkc.md)（英語・対照表つき）。

よくある使い方（書籍リストの整理と重複除去、入力どおりの目録検索、論文の参考文献の ISBN チェック、書誌情報の一括補完、シェルでのパイプ）は [docs/recipes.md](docs/recipes.md)（英語。サンプルはすべてテストで実行）。

## ISBN 検索

ソースごとに独立して試すので、一つがタイムアウトしても残りは続行します。`merge=True` は `order` の全ソースを問い合わせ、項目ごとに最初の非空値を採用します（`source` は `openBD+NDL` のように連結）。最初のソース（多くは openBD）に役割が無いとき、または訳者がいて原タイトルが無いとき、既定の `lookup()` は NDL に 1 回だけ問い合わせ、まだ空の項目をその応答からすべて埋めます（役割、『リーダブルコード』の角征典が訳者として出る、ほか言語・出版地・大きさ・識別子など）。最初のソースがすでに埋めた項目はそのままです。失敗しても最初のソースの結果はそのままです。`order` から `"ndl"` を外すと、この追加の問い合わせはありません。`lookup_many()` は入力順に一括検索し、`rate` で間隔（秒）を指定できます。`fetch(url, params, timeout) -> (status, text)` を渡せば、HTTP クライアントの差し替え・キャッシュ・テスト用スタブが自由です。メモリ上の簡易 TTL キャッシュは `lookup(isbn, fetch=cached(ttl=3600))` で使えます。openBD に分類があれば `Book.ccode`（日本図書コードの C コード、先頭の C は付けない）と `Book.ndc` に入ります。`decode_ccode()` / `Book.ccode_info` は C コードを販売対象・発行形態・内容（大分類・中分類）のラベルに変換します。表は日本図書コード管理センター『利用の手引き 2025年版』p.24 の分類記号一覧表に準拠し、空欄（リザーブ）の中分類は `detail` が空になります。C コードは出版者が選ぶ棚分けの目安で、図書館の分類ではありません。`ndc_class()` / `Book.ndc_info` は NDC 分類記号の 1 桁目、つまり第1次区分（類目）の 10 区分だけを付けます（0 総記、1 哲学、2 歴史、3 社会科学、4 自然科学、5 技術、6 産業、7 芸術、8 言語、9 文学。日本図書館協会の公開ページの表記）。`913.6`、全角数字、`NDC10:` などの前置きを受け付けます。NDC の分類表は日本図書館協会の著作物なので、綱目以下は同梱しません。ISBN の NDL 検索は SRU を使います（OpenSearch ではない）ので、`Book.language` が入ります。openBD の ONIX `Language` からも入ります。`LanguageRole` 01 が `Book.language`、02 が `Book.original_language` です（`jpn` → `ja`）。書名や著者の `search()` も NDL には SRU で問い合わせるので、ヒットにも同じ項目（言語、すべての責任表示、原タイトル）が入ります。SRU には関連度順がないため、最大 100 件の窓を取って `fold()` でこちら側で順位付けし、OpenSearch は SRU が失敗したとき（タイムアウト、HTTP 429、5xx）の代替としてだけ使います。その代替のヒットにも OpenSearch の `dc:extent` から `extent` / `pages` が入ります。NDL は同時リクエストが多いと HTTP 429 を返します。`lookup()` / `lookup_id()` / `lookup_many()` / `search()` は、429 を受けた NDL へのリクエストを 3 秒待って 1 回だけ再試行します（他のソースは再試行しません）。待つ前と、再試行も断られたときに `on_error` へ `RateLimited` が渡ります。`retry=False` / `--no-retry` で無効にできます。`Book.person_readings` で、どの読みが誰のものかを保持します（NDL や openBD は一部の人にしか読みを付けないことがあります）。`sort_key("author")` と BibTeX の `yomi` / `sortname` は著者本人の読みを使い、全著者に読みがあるときに出力します。`Book.reading_of(name)` で一人分を引け、`author_reading` は従来どおりです。翻訳書では NDL の「原タイトル」注記を `Book.original_title`（と原言語 `original_language`、例 `en`）に入れ、biblatex の `origtitle` / `origlanguage` と CSL の `original-title` に出力します（RIS には対応するタグがありません）。`loads()` で読み戻せます。標準の `lookup()` は、最初のソースに訳者がいて原タイトルがないとき、NDL に一度だけ問い合わせて補います。ISBN がなく JP番号・NDLBibID・NCID のどれかがあるときは `lookup_id(jpno=…)`（または `ndl_bibid=` / `ncid=`。一つだけ）です。NDL SRU または CiNii Books を引き、`lookup()` と同じ `Book` を返します。コマンドラインは `hondana lookup --jpno 90035836`。識別子もなく書名や著者だけで探すときは `search()` です。既定では国立国会図書館と Open Library を引き、結果を `fold()` で並べます。NDL SRU のレコードからは `Book.extent` / `pages` / `size`（`237p ; 21cm`。`pages` は単純な `Np` のときだけ）、`Book.publisher_place`（先頭の出版者の出版地）、`Book.subtitle`（NDL の ` : ` 以降。`title` は全体のままで、`Book.main_title` が本題）も入ります。BibTeX には `pagetotal`・`address`・`title` + `subtitle`、CSL には `number-of-pages`・`dimensions`・`publisher-place`・`title-short`、RIS には `CY` を出力します。副題の分割は既定で有効で、`split_subtitle=False` / `--no-split-subtitle` で無効にできます（従来の BibTeX スタイルは `subtitle` を無視します）。`search()` は、書名が検索語と一致するものを先頭に、次に ` : ` より前の本題が一致するものを並べます。ISBN 検索で先に引くソースからも同じ項目を読みます。openBD は `Book.pages`（ONIX の本文ページ数。出版社が入力している場合のみ）と `Book.subtitle`（ONIX の副題を NDL と同じ `本題 : 副題` の形で `title` にも連結。要約の書名がすでにこの形ならそのまま分割）、Open Library は `Book.extent`（`pagination` そのまま）・`Book.pages`（`number_of_pages` または単純な `N p.`）・`Book.publisher_place`、Google Books は `Book.pages` と `Book.subtitle`（`title` はもともと副題を `：` で連結）を入れます。`split_subtitle=False` はこれらすべてに効き、`title` はどちらでも同じです。`merge=True` では、後ろのソースの副題は、そのソースの書名が採用されたときだけ残ります。

`Book.cover` はソースが返す書影 URL だけで、画像はダウンロードしません。いまこの項目を埋められるのは openBD、Google Books、Open Library です。openBD の書影は 2023 年以降かなり少なくなっています。国立国会図書館サーチの書影 API は 2026-03-31 で終了しており、hondana はもともと使っていません。書影が無いのはエラーではなく、空のままです。

典拠形の著者名（`夏目,漱石,1867-1916`、一つの文字列に複数人）は人ごとに分け、生没年を除きます（`parse_names()`）。ソースが役割を示していれば `Book.contributors` に（名前, 役割）を持ち、訳者・編者・監修者・画家は著者ではなくそれぞれの項目に書き出します。ソースが返す読みは `Book.title_reading` / `author_reading` に入り、`Book.sort_key()` で五十音順に並べられます（読みの推測はしません）。ほかに `series` / `volume` / `edition`（さらに `series_number`：シリーズ内の番号だけを持つ項目。BibTeX の `number` と CSL の `collection-number` に出力し、`series` は番号を連結したまま。`series_reading`：NDL が返すシリーズ名の読み。`sort_key("series")` で使い、JSON にも入る。openBD からはさらに `format`（判型：`新書`、`A5` など。JSON のみ）と、出版社の内容紹介・目次 `description` / `toc` も入る。内容紹介は BibTeX・CSL の `abstract` と RIS の `AB` にも出力する）、月までの `issued`（`2003-06`）、JP番号・NDLBibID・NCID（`jpno` / `ndl_bibid` / `ncid`。JSON と表のみ。三つの文献形式には標準の項目がありません）。

ジャパンサーチ：`hondana.jpsearch.JapanSearch` は、データベースごとの利用条件を先に適用してから結果を返します。API利用不可・二次利用不可のデータベースは常に除外、一部項目利用不可のデータベースは明示したときだけ、利用不可の項目を除いて使います。その他のライセンスや独自規約は、内容を確認して許可したものだけ。各レコードにライセンスと出典表示の文言が付きます。`search(sources=(…, "jpsearch"))` と `lookup(isbn, order=(…, "jpsearch"))`（SPARQL エンドポイントで ISBN を完全一致検索）で検索元に追加できます（既定では使いません）。結果の `Book` には `licence` と `attribution`（出典表示）が残ります。BibTeX / RIS / CSL-JSON に書き出すときは、ライセンスと出典がレコードに入ります（BibTeX の `copyright` / `note`、RIS の `N1`、CSL の `license` / `note`）。出典のない記録の出力は以前と同一です。詳しくは [docs/japan-search.md](docs/japan-search.md)（英語）。

ロードマップ：[ROADMAP.md](ROADMAP.md) ・ MIT License
