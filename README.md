# hondana 本棚

[![stars](https://img.shields.io/github/stars/Jasonin2099/hondana?style=flat&label=stars&color=1D1D1F&logo=github)](https://github.com/Jasonin2099/hondana/stargazers)
[![last commit](https://img.shields.io/github/last-commit/Jasonin2099/hondana?style=flat&label=last%20commit&color=1A7F37)](https://github.com/Jasonin2099/hondana/commits/main)
[![license](https://img.shields.io/github/license/Jasonin2099/hondana?style=flat&label=license&color=6E6E73)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3C3C43?style=flat&logo=python&logoColor=white)](https://www.python.org/)

[English](README.en.md) · [日本語](README.ja.md)

给日文 / 中日文书目做「搜得到、对得上」的小工具。零依赖，纯 Python。

做搜书的东西时总会碰到这种事：用户输入 `图书馆`，数据里写的是 `圖書館`；有人敲 `ﾊﾘｰ ﾎﾟｯﾀｰ`，书名是 `ハリー・ポッター`。hondana 把这些折叠成同一个比较用的 key，顺便带了一个 ISBN 查询，按 openBD → 国立国会図書館 → Google Books → Open Library 依次兜底。

> 字表是常用字的起点，能覆盖不少书名和人名，但不是全部。欢迎补字。

## 安装

```bash
pip install hondana-ja
# 或：pip install git+https://github.com/Jasonin2099/hondana
```

## 用法

```python
from hondana import fold, to_isbn13, hyphenate, registration_group, decode_ccode, ndc_class, lookup, lookup_id, lookup_many, search, dedupe, to_bibtex, to_ris, to_csl, loads

fold("圖書館") == fold("图书馆") == fold("図書館")   # True
fold("ﾊﾘｰ・ﾎﾟｯﾀｰ") == fold("はりー ぽったー")         # True
to_isbn13("4-00-310101-4")                           # '9784003101018'
hyphenate("9784003101018")                           # '978-4-00-310101-8'（按 ISBN 国际区段表加连字符，含 978-2 / 978-3 / 978-89、979-…；scripts/update_isbn_ranges.py 可更新）
registration_group("9784003101018")                  # ('978-4', 'Japan')（区段表里的注册组名称，英文）
decode_ccode("C0093")                                 # CCode(code='0093', audience='一般', form='単行本', subject='文学', detail='日本文学、小説・物語')
ndc_class("913.6")                                    # NdcClass(code='913.6', main='9', label='文学', label_en='Literature')（只有 0–9 十个大类）

book = lookup("9784003101018")                 # 走网络；查不到返回 None
book = lookup("9784003101018", merge=True)     # 多源合并，缺字段由后面的源补上
books = lookup_many(["978…", "978…"], rate=0.5)  # 批量查询，rate=每次间隔秒数
print(book.title, book.source, book.ccode, book.ndc)  # ccode / ndc 来自 openBD，没有则为空
print(book.ccode_info, book.ndc_info, book.cover)  # C 代码解码（to_dict() 里是 ccode_labels）；NDC 大类（to_dict() 里是 ndc_class）；cover 是来源给出的封面 URL（openBD / Google Books / Open Library），可能为空，不下载图片
hits = search("吾輩は猫である")                  # 不靠 ISBN：NDL Search 与 Open Library，用 fold() 排序
print(to_bibtex(book))   # 也可 to_ris(book)、to_csl(book)，或 book.to_bibtex()
books = loads(open("list.bib", encoding="utf-8").read())  # 读回 hondana 自己导出的 BibTeX / RIS / CSL-JSON（自动判断格式；含许可和出典（若有），不是通用解析器）
```

命令行：

```bash
python -m hondana fold "ＡＢＣ　入門"
python -m hondana fold --explain "ﾊﾘｰ・ﾎﾟｯﾀｰ"   # 打印每一步的结果
python -m hondana isbn 9784003101018            # 校验并加连字符（不联网）
python -m hondana isbn "文中 ISBN 978-4-00-310101-8 …"  # 从文本里找出 ISBN
python -m hondana isbn --group 9784003101018    # 加连字符并附上注册组名称（Japan 等，Tab 分隔）；--json 里是 group / group_name
python -m hondana ccode C0093 3055              # 解码 C 代码：販売対象 / 発行形態 / 内容（不联网）
python -m hondana ndc 913.6 007                 # NDC 分类号所属的大类：0 総記 … 9 文学（不联网）
python -m hondana lookup 9784003101018          # 联网查询（JSON）
python -m hondana lookup --merge --format table 978… 978…
python -m hondana lookup --format bibtex 9784003101018   # 也可 ris / csl
python -m hondana isbn --find < paper.txt | python -m hondana lookup   # 从 stdin 读 ISBN，默认每次间隔 0.5 秒（--rate 可改）
python -m hondana search "吾輩は猫である"    # 按书名/作者搜（也可用 --title / --author）
python -m hondana search "吾輩は猫である" --source ndl --source jpsearch   # 加上ジャパンサーチ：按各数据库条款过滤，表格下方列出出典；--jp-restricted / --jp-allow DB / --jp-accept cc-by-sa
python -m hondana lookup 9784003101018 --source openbd --source jpsearch --merge   # lookup 也能加 jpsearch（ISBN 精确匹配）
python -m hondana dedupe books.csv           # 按 ISBN 或折叠后的书名+作者报告重复组；--unique clean.csv 写出去重结果
python -m hondana convert list.ris --to bibtex   # 读回导出的 BibTeX / RIS / CSL-JSON 并换成另一种格式（默认 JSON；--from 可指定输入格式）
```

## `fold()` 做了什么

1. NFKC：全角英数→半角，半角片假名→全角
2. 旧字体 / 繁体 / 简体 → 新字体（小字表，见 `_tables.py`）
3. 片假名→平假名，去掉长音 `ー`（可选 `small_kana=True`：小写假名 ぁ→あ、っ→つ；`iteration_marks="expand"`/`"drop"`：处理 々 ゝ ゞ；`itaiji=True`：人名常见异体字 髙→高、﨑→崎；`dashes=True`：统一长音符、波浪号和各种破折号，コ─ヒ─→コーヒー）
4. 小写，去掉空格、标点和书名号

每一步都能单独关掉，比如 `fold(s, kana=False)`；`kana="kata"` 则反过来把平假名统一成片假名。

有些简体字在日文里是另一个字（机 / 機、干、后、叶），故意没收进字表，免得把不同的书混在一起。

为什么不直接用 NFKC：见 [docs/why-not-nfkc.md](docs/why-not-nfkc.md)（英文，附对照表）。

常见用法（整理去重书单、按用户输入搜索目录、检查论文参考文献里的 ISBN、批量补全书目信息、命令行管道）：见 [docs/recipes.md](docs/recipes.md)（英文，示例代码都在测试里跑过）。

## ISBN 查询

`lookup()` 每个来源各自 try，一个超时不会连累后面。`merge=True` 会查完 `order` 里的每个源，按字段取第一个非空值并拼接 `source`（如 `openBD+NDL`）。默认查询时，若首选来源（通常是 openBD）没有角色信息，或有译者却没有原书名，会再向 NDL 请求一次，并用该响应填上所有仍空的字段（角色，例如把《リーダブルコード》的角征典标成译者；以及语言、出版地、篇幅、标识符等）。首选来源已经填过的字段保持不变。NDL 失败则保留原来的结果。`order` 里不含 `"ndl"` 时不会多这一次请求。`lookup_many()` 按输入顺序批量查询，`rate` 控制两次之间的最短间隔秒数。想换 HTTP 库、加缓存或写测试，传一个自己的 `fetch(url, params, timeout) -> (status, text)` 进去就行。要简单的内存缓存可以用 `lookup(isbn, fetch=cached(ttl=3600))`。CiNii Books 是可选来源，默认不查，用 `order=(..., "cinii")` 打开（可设 `HONDANA_CINII_APPID`）。openBD 若带了分类信息，会填入 `Book.ccode`（日本图书 C 代码，不含前导 C）和 `Book.ndc`。`decode_ccode()` / `Book.ccode_info` 把 C 代码解成 販売対象 / 発行形態 / 内容（大分类、中分类）标签，表格依据日本图书代码管理中心《利用の手引き 2025年版》第 24 页的分类记号一览表；表里空白（保留）的中分类，`detail` 为空。C 代码是出版社自选的上架参考，不是图书馆分类。`ndc_class()` / `Book.ndc_info` 只给出 NDC 分类号第一位对应的十个大类（第1次区分：0 総記、1 哲学、2 歴史、3 社会科学、4 自然科学、5 技術、6 産業、7 芸術、8 言語、9 文学，依据日本图书馆协会公开的说明页），接受 `913.6`、全角数字和 `NDC10:` 之类的前缀；NDC 细目表的著作权属于日本图书馆协会，所以不收录二位以下的类目。`lookup()` 向 NDL 查 ISBN 时走 SRU（不再用 OpenSearch），这样能填上 `Book.language`。openBD 的 ONIX `Language` 也会填：`LanguageRole` 01 写入 `Book.language`，02 写入 `Book.original_language`（`jpn` → `ja`）。按书名或作者的 `search()` 向 NDL 也走 SRU，命中的书同样带上这些字段（语言、全部责任表示、原书名）；SRU 没有相关度排序，所以先取最多 100 条的窗口，在本地用 `fold()` 排序，OpenSearch 只在 SRU 失败（超时、HTTP 429、5xx）时作后备；这些后备结果也会从 OpenSearch 的 `dc:extent` 填上 `extent` / `pages`。NDL 在同时请求太多时会返回 HTTP 429；`lookup()`、`lookup_id()`、`lookup_many()` 和 `search()` 会对收到 429 的 NDL 请求等 3 秒后只重试一次（其他来源不重试），并在等待前、以及重试仍被拒绝时通过 `on_error` 传入 `RateLimited`；`retry=False` / `--no-retry` 可关闭。`Book.person_readings` 记录每条读音属于谁（NDL 和 openBD 常常只给部分人注读音），所以 `sort_key("author")` 和 BibTeX 的 `yomi` / `sortname` 用的是作者本人的读音，只要每位作者都有读音就会写出；`Book.reading_of(name)` 可按人名查一个，`author_reading` 保持原样。翻译书会把 NDL 的「原タイトル」注记读进 `Book.original_title`（以及原文语言 `original_language`，如 `en`），导出为 biblatex 的 `origtitle` / `origlanguage` 和 CSL 的 `original-title`（RIS 没有对应标签），`loads()` 能读回。默认的 `lookup()` 在第一个来源有译者却没有原书名时，会向 NDL 补查一次。没有 ISBN、只有 JP番号 / NDLBibID / NCID 时用 `lookup_id(jpno=…)`（或 `ndl_bibid=` / `ncid=`，三者只给一个），走 NDL SRU 或 CiNii Books，返回同一套 `Book`；命令行是 `hondana lookup --jpno 90035836`。没有标识符、只有书名或作者时用 `search()`，默认查国立国会图书馆和 Open Library，结果用 `fold()` 排序。NDL SRU 记录还会给出 `Book.extent` / `pages` / `size`（`237p ; 21cm`，只有单纯的 `Np` 才有 `pages`）、`Book.publisher_place`（第一个出版者的出版地）和 `Book.subtitle`（NDL 的 ` : ` 之后的部分；`title` 仍是完整书名，正题见 `Book.main_title`）。BibTeX 输出 `pagetotal`、`address` 以及 `title` + `subtitle`，CSL 输出 `number-of-pages`、`dimensions`、`publisher-place` 和 `title-short`，RIS 输出 `CY`。副标题拆分默认开启，`split_subtitle=False` / `--no-split-subtitle` 可关闭（传统 BibTeX 样式会忽略 `subtitle`）。`search()` 把书名与检索词完全一致的排在最前，其次是 ` : ` 之前的正题一致的。ISBN 查询先问的那几个来源现在也会填这些字段：openBD 给 `Book.pages`（ONIX 的正文页数，仅出版社填了才有）和 `Book.subtitle`（ONIX 的副标题会像 NDL 那样以 `正题 : 副题` 并进 `title`；摘要里的书名本来就是这种写法时直接拆分）；Open Library 给 `Book.extent`（`pagination` 原样）、`Book.pages`（`number_of_pages` 或单纯的 `N p.`）和 `Book.publisher_place`；Google Books 给 `Book.pages` 和 `Book.subtitle`（它的 `title` 本来就用 `：` 连着副标题）。`split_subtitle=False` 对这些来源同样有效，`title` 两种情况下都一样。`merge=True` 时，后面来源的副标题只在采用了它的书名时才保留。

`Book.cover` 只保存来源给出的封面 URL，hondana 不会下载图片。目前能填这个字段的来源是 openBD、Google Books 和 Open Library。openBD 自 2023 年起封面少了很多；NDL Search 的封面 API 已于 2026-03-31 结束，hondana 从未使用过它。没有封面不是错误，字段为空即可。

图书馆的规范名形式（`夏目,漱石,1867-1916`、一个字符串里多人）会被拆成人名并去掉生卒年（`parse_names()`）；来源给出职责时 `Book.contributors` 保存（名字, 职责）对，译者、编者、监修、插画分别导出到各自字段而不是作者。来源本身带的读音在 `Book.title_reading` / `author_reading`，`Book.sort_key()` 按五十音排序（不自动生成读音）。另有 `series` / `volume` / `edition`（另有 `series_number`，只放丛书内的编号，导出为 BibTeX 的 `number` 和 CSL 的 `collection-number`，`series` 仍连着编号；以及 `series_reading`，NDL 给出的丛书名读音，`sort_key("series")` 会用到，也出现在 JSON 里；openBD 还会填 `format`（判型：`新書`、`A5` 等，只在 JSON 里）以及出版社的内容简介和目录 `description` / `toc`，简介也会导出为 BibTeX、CSL 的 `abstract` 和 RIS 的 `AB`）、精确到月的 `issued`（`2003-06`），以及 JP番号、NDLBibID、NCID（`jpno` / `ndl_bibid` / `ncid`，只出现在 JSON 和表格里，三种文献格式没有对应的标准字段）。

ジャパンサーチ：`hondana.jpsearch.JapanSearch` 检索日本国家级元数据平台，并先按每个数据库自己的条款过滤——禁止 API 使用或禁止二次利用的数据库一律跳过；“一部項目利用不可”的数据库只在明确开启时使用，并去掉受限字段；其他许可或自定条款需要你看过后手动放行；每条记录都带许可类型和出处署名（出典）文字。可作为 `search(sources=(…, "jpsearch"))` 和 `lookup(isbn, order=(…, "jpsearch"))`（经 SPARQL 端点按 ISBN 精确匹配）的可选来源（默认不启用），返回的 `Book` 保留 `licence` 和 `attribution`（出典署名）。导出成 BibTeX / RIS / CSL-JSON 时，许可和出典会写入记录本身（BibTeX 的 `copyright` / `note`，RIS 的 `N1`，CSL 的 `license` / `note`）；没有出典的记录导出结果与以前完全相同。说明见 [docs/japan-search.md](docs/japan-search.md)（英文）。

## 测试

```bash
pip install pytest && python -m pytest -q
```

## 计划

见 [ROADMAP.md](ROADMAP.md)。

MIT License
