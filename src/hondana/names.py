"""Split and parse the author strings book sources send.

openBD, NDL Search and CiNii give library *authority forms* — family name,
given name and life dates separated by commas — and sometimes several
people in one string::

    夏目,漱石,1867-1916                 (openBD, no spaces)
    夏目, 漱石, 1867-1916               (NDL / ONIX)
    Rowling,J.K,1965- 松岡,佑子         (openBD, two people)
    夏目漱石／著  ·  夏目漱石 [著]        (a role word glued on)

:func:`parse_names` turns these into :class:`Name` records: life dates are
dropped, role words removed, one string becomes several people where the
source packed them together, and ``family, given`` is kept apart for CJK
and Western names alike. nameparser and bibtexparser only know Western /
BibTeX name syntax, hence this small parser.
"""
from __future__ import annotations

import re
from typing import List, NamedTuple

__all__ = ["Name", "Contributor", "parse_names", "parse_contributors", "ROLES", "role_of"]

# Role words → role keys. ``author`` is also what a name with no role word gets.
ROLES = {
    "著": "author", "作": "author", "文": "author", "著者": "author", "共著": "author",
    "撰": "author", "原作": "author",
    "編": "editor", "編集": "editor", "共編": "editor", "編著": "editor",
    "訳": "translator", "翻訳": "translator", "共訳": "translator", "監訳": "translator",
    "監修": "supervisor",
    "絵": "illustrator", "画": "illustrator", "作画": "illustrator", "イラスト": "illustrator",
    "写真": "contributor",
}
# Multi-character role words (and 著 / 編 / 訳) are stripped even when glued to
# the name (「夏目漱石著」); short ones that also end real given names (作 in
# 耕作, 文 in 和文, 画, 絵) only after a space, ∥, ／ or inside brackets.
_ROLES_GLUED = r"編著|共著|共編|共訳|編集|監修|監訳|翻訳|著|編|訳|撰"
_ROLES_SPACED = _ROLES_GLUED + r"|原作|作画|作|文|絵|画|イラスト|写真"
_ROLE_WORD = re.compile(_ROLES_SPACED)
_ROLE_TOKEN = re.compile(r"^[\[［(（]?(?:%s)[\]］)）]?$" % _ROLES_SPACED)
_ROLE_TAIL = re.compile(
    r"(?:(?:\s+|∥)[\[［(（]?(?:%s)[\]］)）]?|[\[［(（](?:%s)[\]］)）]|(?<=\S)(?:%s))$"
    % (_ROLES_SPACED, _ROLES_SPACED, _ROLES_GLUED)
)
# Between people. "and" is the BibTeX separator, "; " what hondana.reimport writes.
_LIST_SPLIT = re.compile(r"\s*(?:、|，|;|；|／|/|\band\b)\s*")
# A life-date field: 1867-1916, 1965-, -1916, 1900?-1950?, 生没年不詳.
_DATES = re.compile(r"^(?:\d{3,4}\??\s*[-‐–]\s*(?:\d{3,4}\??)?|[-‐–]\s*\d{3,4}\??|\d{3,4}\??|生没年不詳)$")
# A life date followed by another person: "Rowling,J.K,1965- 松岡,佑子".
_DATES_THEN_NEXT = re.compile(r"(,\s*(?:\d{3,4}\??\s*[-‐–]\s*(?:\d{3,4}\??)?|[-‐–]\s*\d{3,4}\??))\s+(?=\S)")
_CJK = r"\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff々〆ヶ"
_CJK_SPACED = re.compile(r"^([%s]+)[ \u3000]+([%s]+)$" % (_CJK, _CJK))


class Name(NamedTuple):
    """One person. Either ``family`` (+ ``given``) or ``literal`` is set."""

    family: str = ""
    given: str = ""
    literal: str = ""

    def __str__(self) -> str:
        if self.family and self.given:
            return f"{self.family}, {self.given}"
        return self.literal or self.family or self.given


def role_of(word: str) -> str:
    """Role key for a role word: ``role_of("訳") == "translator"``; unknown → ``"author"``."""
    return ROLES.get((word or "").strip("[]［］()（） \u3000∥"), "author")


class Contributor(NamedTuple):
    """A person and their role key (``author``, ``editor``, ``translator``,
    ``supervisor``, ``illustrator`` or ``contributor``)."""

    name: Name
    role: str = "author"


def _strip_role(text: str) -> "tuple[str, str]":
    """``("夏目漱石", "著")`` from ``"夏目漱石 著"``; the role word is ``""`` if none."""
    role, prev = "", None
    while prev != text:
        prev = text
        m = _ROLE_TAIL.search(text)
        if m:
            if not role:
                w = _ROLE_WORD.search(m.group(0))
                role = w.group(0) if w else ""
            text = text[:m.start()].strip()
    return text, role


def _entries(text: str) -> List[str]:
    text = _DATES_THEN_NEXT.sub("\\1\x1f", text)
    out: List[str] = []
    for chunk in _LIST_SPLIT.split(text):
        for part in chunk.split("\x1f"):
            part = part.strip()
            if not part:
                continue
            # openBD's compact form has no space after its commas, so a space
            # there separates people: "夏目,漱石 森,鷗外".
            if "," in part and not re.search(r",\s", part) and re.search(r"\s", part):
                out.extend(p for p in part.split() if p)
            else:
                out.append(part)
    return out


def _name(entry: str) -> "tuple[Name | None, str]":
    token = _ROLE_TOKEN.match(entry)
    if token:
        w = _ROLE_WORD.search(entry)
        return None, w.group(0) if w else ""
    fields = [f.strip() for f in entry.split(",")]
    fields = [f for f in fields if f and not _DATES.match(f)]
    role = ""
    if fields:
        fields[-1], role = _strip_role(fields[-1])
        fields = [f for f in fields if f and not _ROLE_TOKEN.match(f)]
    if not fields:
        return None, role
    if len(fields) >= 2:
        return Name(family=fields[0], given=" ".join(fields[1:])), role
    m = _CJK_SPACED.match(fields[0])
    if m:  # 「夏目 漱石」: CJK names are written family first
        return Name(family=m.group(1), given=m.group(2)), role
    return Name(literal=fields[0]), role


def parse_contributors(text: str) -> List[Contributor]:
    """Parse a source's author string into people with roles.

    A role word applies to the names before it back to the previous role
    word, as in a 責任表示 (``A、B著、C訳`` → A and B authors, C translator).
    Names with no role word are authors.

    >>> [(str(c.name), c.role) for c in parse_contributors("Dustin Boswell/Trevor Foucher 著、角征典 訳")]
    [('Dustin Boswell', 'author'), ('Trevor Foucher', 'author'), ('角征典', 'translator')]
    """
    out: List[Contributor] = []
    pending: List[Name] = []
    for entry in _entries((text or "").strip()):
        name, word = _name(entry)
        if name is not None:
            pending.append(name)
        if word:
            role = role_of(word)
            out.extend(Contributor(n, role) for n in pending)
            pending = []
    out.extend(Contributor(n, "author") for n in pending)
    return out


def parse_names(text: str) -> List[Name]:
    """Parse a source's author string into people (any role).

    >>> [str(n) for n in parse_names("Rowling,J.K,1965- 松岡,佑子")]
    ['Rowling, J.K', '松岡, 佑子']
    >>> parse_names("夏目, 漱石, 1867-1916")
    [Name(family='夏目', given='漱石', literal='')]
    >>> [str(n) for n in parse_names("森鷗外、夏目漱石／著")]
    ['森鷗外', '夏目漱石']
    """
    return [c.name for c in parse_contributors(text)]
