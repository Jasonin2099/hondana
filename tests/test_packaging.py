"""Keep the declared Python versions in pyproject.toml in step with CI."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _ci_versions() -> "list[tuple[int, int]]":
    text = (ROOT / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    m = re.search(r"^\s*python:\s*\[([^\]]*)\]", text, re.M)
    assert m, "python matrix not found in test.yml"
    return [(int(v.split(".")[0]), int(v.split(".")[1])) for v in re.findall(r'"(\d+\.\d+)"', m.group(1))]


def _pyproject() -> str:
    return (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_requires_python_floor_is_tested_in_ci() -> None:
    # 0.3.0–0.5.0 declared >=3.8, but `import hondana` fails on 3.8
    # (`dict[str, str]` annotations in _isbn_ranges.py) and CI never ran it.
    m = re.search(r'^requires-python\s*=\s*">=(\d+)\.(\d+)"', _pyproject(), re.M)
    assert m
    assert (int(m.group(1)), int(m.group(2))) == min(_ci_versions())


def test_version_classifiers_match_ci() -> None:
    declared = sorted(
        (3, int(x)) for x in re.findall(r'"Programming Language :: Python :: 3\.(\d+)"', _pyproject())
    )
    assert declared == sorted(_ci_versions())
