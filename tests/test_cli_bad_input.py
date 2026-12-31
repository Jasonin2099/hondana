"""CLI exit codes and error messages for bad input (no network)."""
import pytest

from hondana.__main__ import main


def test_convert_missing_file_is_an_error(capsys, tmp_path):
    missing = tmp_path / "no-such.bib"
    assert main(["convert", str(missing)]) == 1
    err = capsys.readouterr().err
    assert "cannot read" in err and str(missing) in err
    assert "Traceback" not in err


def test_convert_directory_is_an_error(capsys, tmp_path):
    assert main(["convert", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "cannot read" in err
    assert "Traceback" not in err


def test_convert_undecodable_file_is_an_error(capsys, tmp_path):
    path = tmp_path / "latin1.bib"
    path.write_bytes(b"@book{x, title={caf\xe9}}\n")
    assert main(["convert", str(path)]) == 1
    err = capsys.readouterr().err
    assert "cannot read" in err
    assert "Traceback" not in err


def test_dedupe_missing_file_is_an_error(capsys, tmp_path):
    missing = tmp_path / "no-such.csv"
    assert main(["dedupe", str(missing)]) == 1
    err = capsys.readouterr().err
    assert "cannot read" in err and str(missing) in err
    assert "Traceback" not in err


def test_dedupe_directory_is_an_error(capsys, tmp_path):
    assert main(["dedupe", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "cannot read" in err
    assert "Traceback" not in err


def test_dedupe_cannot_write_output_directory(capsys, tmp_path):
    src = tmp_path / "books.csv"
    src.write_text("title,author,isbn\n猫,夏目,9784003101018\n", encoding="utf-8")
    assert main(["dedupe", str(src), "--unique", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "cannot write" in err
    assert "Traceback" not in err


def test_search_limit_must_be_at_least_one(capsys):
    with pytest.raises(SystemExit) as e:
        main(["search", "--limit", "0", "猫"])
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "must be at least 1" in err

    with pytest.raises(SystemExit) as e:
        main(["search", "--limit", "-3", "猫"])
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "must be at least 1" in err
