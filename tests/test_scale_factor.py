"""Scale-factor parsing and resolution. Pure Python: no DuckDB work, no network."""

import sys

import pytest

import duckdb_tpcds_generator
from duckdb_tpcds_generator import (
    DEFAULT_SCALE_FACTOR,
    parse_args,
    parse_scale_factor,
    resolve_scale_factor,
)


class FakeStdin:
    def __init__(self, tty: bool):
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


def use_stdin(monkeypatch, tty: bool) -> None:
    monkeypatch.setattr(sys, "stdin", FakeStdin(tty))


def must_not_prompt():
    raise AssertionError("the interactive prompt must not run")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("SCALE_FACTOR", raising=False)
    monkeypatch.delenv("OUTPUT_DIR", raising=False)


# --- parse_scale_factor -----------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1", 1),
        ("10", 10),
        ("1000", 1000),
        ("1.0", 1),  # integral values are normalised to int
        ("0.01", 0.01),
        ("0.5", 0.5),
        ("2.5", 2.5),
        ("1e-2", 0.01),
    ],
)
def test_parse_scale_factor_accepts_valid_values(text, expected):
    result = parse_scale_factor(text)
    assert result == expected
    assert type(result) is type(expected)


@pytest.mark.parametrize("text", ["", "   ", "abc", "1,5"])
def test_parse_scale_factor_rejects_non_numbers(text):
    with pytest.raises(ValueError, match="invalid scale factor"):
        parse_scale_factor(text)


@pytest.mark.parametrize("text", ["0", "0.0", "-1", "-0.5", "nan", "inf", "-inf"])
def test_parse_scale_factor_rejects_non_positive_and_infinite(text):
    with pytest.raises(ValueError, match="must be a positive number"):
        parse_scale_factor(text)


# --- command-line parsing ---------------------------------------------------


def test_cli_scale_factor_and_output_dir_are_parsed():
    args = parse_args(["--scale-factor", "0.01", "--output-dir", "out"])
    assert args.scale_factor == 0.01
    assert args.output_dir == "out"


def test_cli_scale_factor_defaults_to_none_so_resolution_can_fall_through():
    args = parse_args([])
    assert args.scale_factor is None
    assert args.output_dir is None


def test_cli_rejects_invalid_scale_factor(capsys):
    with pytest.raises(SystemExit) as exc:
        parse_args(["--scale-factor=-1"])
    assert exc.value.code == 2
    assert "scale factor must be a positive number" in capsys.readouterr().err


# --- resolve_scale_factor: CLI > SCALE_FACTOR env > default (non-TTY) -------


def test_cli_wins_over_env(monkeypatch):
    monkeypatch.setenv("SCALE_FACTOR", "10")
    use_stdin(monkeypatch, tty=False)
    assert resolve_scale_factor(5) == 5


def test_env_is_used_when_cli_is_missing(monkeypatch):
    monkeypatch.setenv("SCALE_FACTOR", "10")
    use_stdin(monkeypatch, tty=False)
    assert resolve_scale_factor(None) == 10


def test_env_fraction_is_parsed(monkeypatch):
    monkeypatch.setenv("SCALE_FACTOR", "0.01")
    use_stdin(monkeypatch, tty=False)
    assert resolve_scale_factor(None) == 0.01


def test_blank_env_is_treated_as_unset(monkeypatch):
    monkeypatch.setenv("SCALE_FACTOR", "   ")
    use_stdin(monkeypatch, tty=False)
    assert resolve_scale_factor(None) == DEFAULT_SCALE_FACTOR


def test_invalid_env_exits_with_a_clear_message(monkeypatch):
    monkeypatch.setenv("SCALE_FACTOR", "lots")
    use_stdin(monkeypatch, tty=False)
    with pytest.raises(SystemExit, match="SCALE_FACTOR"):
        resolve_scale_factor(None)


def test_default_is_used_when_nothing_is_set_and_stdin_is_not_a_tty(
    monkeypatch, capsys
):
    use_stdin(monkeypatch, tty=False)
    monkeypatch.setattr(duckdb_tpcds_generator, "get_scale_factor", must_not_prompt)

    assert resolve_scale_factor(None) == DEFAULT_SCALE_FACTOR

    out = capsys.readouterr().out
    assert "WARNING" in out
    assert f"using default {DEFAULT_SCALE_FACTOR}" in out


# --- resolve_scale_factor: interactive prompt (TTY only) --------------------


def test_tty_prompts_when_nothing_is_set(monkeypatch):
    use_stdin(monkeypatch, tty=True)
    monkeypatch.setattr(duckdb_tpcds_generator, "get_scale_factor", lambda: 7)
    assert resolve_scale_factor(None) == 7


def test_tty_does_not_prompt_when_cli_or_env_is_given(monkeypatch):
    use_stdin(monkeypatch, tty=True)
    monkeypatch.setattr(duckdb_tpcds_generator, "get_scale_factor", must_not_prompt)

    monkeypatch.setenv("SCALE_FACTOR", "10")
    assert resolve_scale_factor(None) == 10
    assert resolve_scale_factor(5) == 5
