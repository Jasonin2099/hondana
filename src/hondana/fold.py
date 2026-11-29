"""Text folding for matching Japanese / CJK book metadata.

``fold()`` produces a *matching key*, not display text: it is lossy on purpose.
Each step can be switched off when you need something gentler.
"""
from __future__ import annotations

import re
import unicodedata

from ._tables import EXTRA_FOLD, HAN_MAP, ITAIJI, KYU_TO_SHIN, SIMP_TO_SHIN

__all__ = [
    "fold", "kata_to_hira", "hira_to_kata", "to_shinjitai", "width", "strip_reading_lines", "fold_small_kana",
    "fold_iteration_marks", "fold_steps", "fold_itaiji", "fold_dashes", "gojuon_key",
]

_HAN_TRANS = str.maketrans(HAN_MAP)
_KYU_TRANS = str.maketrans(KYU_TO_SHIN)
_SIMP_TRANS = str.maketrans(SIMP_TO_SHIN)
_EXTRA_TRANS = str.maketrans(EXTRA_FOLD)
_ITAIJI_TRANS = str.maketrans(ITAIJI)
_SMALL_KANA = str.maketrans(
    "ぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶ",
    "あいうえおつやゆよわかけアイウエオツヤユヨワカケ",
)
_SPACE_RE = re.compile(r"[\s\u3000]+")
_PUNCT_RE = re.compile(r"[\s:：・･\-‐=＝,，、。.．!！?？'\"“”‘’()（）\[\]［］~]+")


# NFKC turns the spacing marks ゛ ゜ (U+309B/C) into a space + combining mark,
# which then never joins the kana before it: 「か゛」 would stay two characters.
_LOOSE_MARK_RE = re.compile(r"(?<=[ぁ-ヿ]) (?=[゙゚])")


def width(text: str) -> str:
    """Full-width ASCII → half-width, half-width katakana → full-width (NFKC).

    Voiced / semi-voiced marks are joined to the kana before them, whether they
    come as combining U+3099/U+309A or as the spacing 「゛」「゜」 some catalogues use:

    >>> width("カ゛") == width("ガ") == width("ｶﾞ") == "ガ"
    True

    A mark that has no precomposed form with its kana (「あ゛」) is kept as a
    combining mark.
    """
    s = unicodedata.normalize("NFKC", text)
    if "゙" in s or "゚" in s:
        s = unicodedata.normalize("NFC", _LOOSE_MARK_RE.sub("", s))
    return s


def kata_to_hira(text: str) -> str:
    """ァ-ヶ → ぁ-ゖ. Leaves ー and other marks alone."""
    return "".join(chr(ord(c) - 0x60) if "\u30a1" <= c <= "\u30f6" else c for c in text)


def hira_to_kata(text: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "\u3041" <= c <= "\u3096" else c for c in text)


def fold_small_kana(text: str) -> str:
    """Small kana → full-size (ぁ→あ, っ→つ, ャ→ヤ, ヶ→ケ), for fuzzy matching
    when one source writes 「キャット」 and another 「キヤツト」 (old-style catalogues)."""
    return text.translate(_SMALL_KANA)


def fold_itaiji(text: str) -> str:
    """Variant kanji common in names → standard form (髙→高, 﨑→崎, 𠮷→吉).

    >>> fold_itaiji("髙橋") == "高橋"
    True
    """
    return text.translate(_ITAIJI_TRANS)


# Dash-like and tilde-like characters seen in catalogue data. After kana they
# are almost always a stand-in for the long-vowel mark (「コ─ヒ─」「すご〜い」).
_DASHES = "-‐‑‒–—―−－─━﹣ｰ"
_TILDES = "~〜～∼〰"
_DASH_RE = re.compile(f"[{re.escape(_DASHES + _TILDES)}ー]")
_KANA_BEFORE = re.compile(r"[ぁ-ゖァ-ヺー]")


def fold_dashes(text: str) -> str:
    """Unify long-vowel marks, tildes and dash variants.

    Right after kana, any of them becomes 「ー」; elsewhere dashes become ``-``
    and tildes ``~``:

    >>> fold_dashes("コ─ヒ━")
    'コーヒー'
    >>> fold_dashes("1—2 〜 3")
    '1-2 ~ 3'
    """
    def repl(m: "re.Match[str]") -> str:
        c = m.group()
        i = m.start()
        if i and _KANA_BEFORE.match(text, i - 1):
            return "ー"
        if c == "ー":
            return c
        return "~" if c in _TILDES else "-"

    return _DASH_RE.sub(repl, text)


_KANA_MARKS = {"ゝ": False, "ゞ": True, "ヽ": False, "ヾ": True}


def _voicing(c: str, voiced: bool) -> str:
    """Return ``c`` with dakuten added (voiced) or removed (unvoiced), if possible."""
    base = unicodedata.normalize("NFD", c)[0]
    if not voiced:
        return base
    v = unicodedata.normalize("NFC", base + "\u3099")
    return v if len(v) == 1 else base


def fold_iteration_marks(text: str, mode: str = "expand") -> str:
    """Handle iteration marks 々 ゝ ゞ ヽ ヾ.

    ``mode="expand"`` repeats the previous character (「時々」→「時時」,
    「いすゞ」→「いすず」, 「こゝろ」→「こころ」); ``mode="drop"`` removes them.
    A mark with nothing before it is dropped in either mode.
    """
    if mode not in ("expand", "drop"):
        raise ValueError(f"mode must be 'expand' or 'drop', not {mode!r}")
    out: list[str] = []
    for c in text:
        if c == "々" or c in _KANA_MARKS:
            if mode == "expand" and out and not out[-1].isspace():
                prev = out[-1]
                out.append(prev if c == "々" else _voicing(prev, _KANA_MARKS[c]))
            continue
        out.append(c)
    return "".join(out)


def to_shinjitai(text: str, *, simplified: bool = True, kyujitai: bool = True) -> str:
    """Map kyujitai / traditional and (optionally) simplified Chinese to shinjitai."""
    if simplified and kyujitai:
        return text.translate(_HAN_TRANS)
    if kyujitai:
        return text.translate(_KYU_TRANS)
    if simplified:
        return text.translate(_SIMP_TRANS)
    return text


def fold(
    text: str | None,
    *,
    kana: "bool | str" = True,
    han: bool = True,
    long_vowel: bool = True,
    punctuation: bool = True,
    lower: bool = True,
    small_kana: bool = False,
    iteration_marks: str | None = None,
    itaiji: bool = False,
    dashes: bool = False,
) -> str:
    """Return a key so that 「圖書館」「图书馆」「図書館」 compare equal, as do
    「ハリー・ポッター」「はりーぽったー」「ﾊﾘｰ ﾎﾟｯﾀｰ」 and 「ＡＢＣ」「abc」.

    >>> fold("ﾊﾘｰ・ﾎﾟｯﾀｰ") == fold("はりー ぽったー")
    True
    >>> fold("圖書館") == fold("图书馆") == fold("図書館")
    True

    ``small_kana=True`` additionally folds small kana to full size (off by
    default because it merges e.g. 「きって」 and 「きつて」):

    >>> fold("キャット", small_kana=True) == fold("キヤツト", small_kana=True)
    True

    ``kana`` picks the script kana are folded to: ``True``/``"hira"`` (default)
    turns katakana into hiragana, ``"kata"`` turns hiragana into katakana
    (handy when the key is shown to people used to katakana readings), and
    ``False`` leaves both alone:

    >>> fold("はりー ぽったー", kana="kata", long_vowel=False)
    'ハリーポッター'

    ``iteration_marks="expand"`` or ``"drop"`` handles 々 ゝ ゞ (off by default):

    >>> fold("いすゞ", iteration_marks="expand") == fold("いすず")
    True

    ``itaiji=True`` folds variant kanji common in names (off by default):

    >>> fold("髙橋", itaiji=True) == fold("高橋")
    True

    ``dashes=True`` unifies long-vowel marks, tildes and dash variants (off by
    default); useful with ``long_vowel=False``:

    >>> fold("コ─ヒ─", dashes=True, long_vowel=False) == fold("コーヒー", long_vowel=False)
    True
    """
    steps = fold_steps(
        text, kana=kana, han=han, long_vowel=long_vowel, punctuation=punctuation, lower=lower,
        small_kana=small_kana, iteration_marks=iteration_marks, itaiji=itaiji, dashes=dashes,
    )
    return steps[-1][1] if steps else ""


def fold_steps(
    text: str | None,
    *,
    kana: "bool | str" = True,
    han: bool = True,
    long_vowel: bool = True,
    punctuation: bool = True,
    lower: bool = True,
    small_kana: bool = False,
    iteration_marks: str | None = None,
    itaiji: bool = False,
    dashes: bool = False,
) -> "list[tuple[str, str]]":
    """Same options as :func:`fold`, but return ``(step, result)`` for every step
    that ran, so you can see which one made two strings (not) match.

    >>> [name for name, _ in fold_steps("ﾊﾘｰ・ﾎﾟｯﾀｰ")]
    ['width', 'han', 'kana', 'lower', 'long_vowel', 'punctuation']
    """
    if kana not in (True, False, None, "hira", "kata"):
        raise ValueError(f"kana must be True, False, 'hira' or 'kata', not {kana!r}")
    if not text:
        return []
    out: list[tuple[str, str]] = []
    s = width(text).translate(_EXTRA_TRANS)
    out.append(("width", s))
    if dashes:
        s = fold_dashes(s)
        out.append(("dashes", s))
    if iteration_marks is not None:
        s = fold_iteration_marks(s, iteration_marks)
        out.append(("iteration_marks", s))
    if itaiji:
        s = fold_itaiji(s)
        out.append(("itaiji", s))
    if han:
        s = to_shinjitai(s)
        out.append(("han", s))
    if kana is True or kana == "hira":
        s = kata_to_hira(s)
        out.append(("kana", s))
    elif kana == "kata":
        s = hira_to_kata(s)
        out.append(("kana", s))
    if small_kana:
        s = fold_small_kana(s)
        out.append(("small_kana", s))
    if lower:
        s = s.casefold()
        out.append(("lower", s))
    if long_vowel:
        s = s.replace("ー", "")
        out.append(("long_vowel", s))
    if punctuation:
        out.append(("punctuation", _PUNCT_RE.sub("", s)))
    else:
        out.append(("spaces", _SPACE_RE.sub(" ", s).strip()))
    return out


_HAS_KANJI_OR_HIRA = re.compile(r"[\u3040-\u309f\u4e00-\u9fff]")


def strip_reading_lines(value: str) -> str:
    """Catalogues often append a katakana reading on its own line
    (``"吾輩は猫である\\nワガハイ ワ ネコ デ アル"``). Keep the first line and any
    later line that contains kanji or hiragana."""
    lines = value.split("\n")
    return "\n".join(l for i, l in enumerate(lines) if i == 0 or _HAS_KANJI_OR_HIRA.search(l))


_VOWEL_OF = {}
for _v, _row in zip("あいうえお", (
    "あかさたなはまやらわがざだばぱぁゃゎ",
    "いきしちにひみりゐぎじぢびぴぃ",
    "うくすつぬふむゆるぐずづぶぷぅっゅゔ",
    "えけせてねへめれゑげぜでべぺぇ",
    "おこそとのほもよろをごぞどぼぽぉょ",
)):
    for _c in _row:
        _VOWEL_OF[_c] = _v


def _expand_long_vowels(s: str) -> str:
    out: list[str] = []
    for c in s:
        if c == "ー" and out and out[-1] in _VOWEL_OF:
            c = _VOWEL_OF[out[-1]]
        out.append(c)
    return "".join(out)


def gojuon_key(text: str | None) -> "tuple[int, str, str, str]":
    """Sort key for 五十音順 (Japanese dictionary order) of a *reading*.

    Katakana and hiragana sort together; voiced marks, small kana and the
    long-vowel mark only break ties, as in Japanese dictionaries (``ー``
    counts as the vowel before it, so ハーブ sorts as はあふ):

    >>> sorted(["ガム", "かめ", "カード", "きつね"], key=gojuon_key)
    ['カード', 'ガム', 'かめ', 'きつね']

    Text starting with kana sorts first, then Latin letters and digits, then
    anything else (kanji with no reading), each group in code-point order.
    Readings are not generated: pass a source's reading (``Book.title_reading``).
    """
    raw = text or ""
    folded = fold(raw, long_vowel=False, iteration_marks="expand")
    expanded = _expand_long_vowels(fold_small_kana(folded))
    base = "".join(c for c in unicodedata.normalize("NFD", expanded) if c not in "\u3099\u309a")
    base = unicodedata.normalize("NFC", base)
    first = base[:1]
    group = 0 if "\u3041" <= first <= "\u309f" else 1 if first.isascii() and first.isalnum() else 2
    return group, base, folded, raw
