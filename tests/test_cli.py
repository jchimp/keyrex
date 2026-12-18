import base64
import re

import pyperclip
import pytest
from rich.console import Console

from keyrex import cli
from keyrex import generators as g


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[str, str]:
    assert cli.run(list(args)) == 0
    out, err = capsys.readouterr()
    # Summary has blank-line padding and an indent; tests check its content only.
    return out.rstrip("\n"), err.strip()


# Code names have no strength figure; they get their own tests below.
@pytest.mark.parametrize("mode", [m for m in cli.MODES if m != "codename"])
def test_default_run_splits_value_and_summary(
    capsys: pytest.CaptureFixture[str], mode: str
) -> None:
    out, err = _run(capsys, f"--{mode}")
    assert out and "\n" not in out
    assert err.startswith(f"{mode} | ")
    assert re.search(r"\d+ bits \(\w[\w ]*\)$", err)


def test_key_defaults(capsys: pytest.CaptureFixture[str]) -> None:
    out, err = _run(capsys, "--key")
    assert re.fullmatch(r"[0-9a-f]{64}", out)
    assert err == "key | 256-bit | hex | 256 bits (Very strong)"


def test_key_options(capsys: pytest.CaptureFixture[str]) -> None:
    out, _ = _run(capsys, "--key", "--bits", "128", "--format", "base64")
    assert len(base64.b64decode(out)) == 16


def test_random_options(capsys: pytest.CaptureFixture[str]) -> None:
    out, err = _run(capsys, "--random", "--length", "32", "--no-upper", "--no-lower")
    assert re.fullmatch(r"[0-9]{32}", out)
    assert "length 32 | digits" in err


def test_diceware_options(capsys: pytest.CaptureFixture[str]) -> None:
    out, _ = _run(capsys, "--diceware", "--words", "4", "--sep", "-")
    words = out.split("-")
    assert len(words) == 4
    assert set(words) <= set(g.load_eff_wordlist())


def test_phrase_options(capsys: pytest.CaptureFixture[str]) -> None:
    out, err = _run(capsys, "--phrase", "--no-cap", "--no-num")
    assert out.islower() and out.isalpha()
    assert "cap off | number off | symbol off" in err


def test_combo_parts(capsys: pytest.CaptureFixture[str]) -> None:
    out, err = _run(capsys, "--combo", "--parts", "noun,number", "--sep", "_", "--cap")
    noun, num = out.split("_")
    assert noun[0].isupper() and num.isdigit()
    assert "noun,number" in err


def test_codename_defaults(capsys: pytest.CaptureFixture[str]) -> None:
    out, err = _run(capsys, "--codename")
    assert re.fullmatch(r"[A-Z][a-z]+ [A-Z][a-z]+", out)
    assert err == "codename | pair | title | 1 name"


def test_codename_options(capsys: pytest.CaptureFixture[str]) -> None:
    out, err = _run(capsys, "--codename", "--type", "operation", "--count", "4",
                    "--case", "kebab")
    lines = out.split("\n")
    assert len(lines) == 4
    assert all(re.fullmatch(r"operation-[a-z]+-[a-z]+", line) for line in lines)
    assert err == "codename | operation | kebab | 4 names"


@pytest.mark.parametrize("args", [
    ["--key", "--length", "30"],
    ["--phrase", "--sep", "-"],
    ["--length", "30"],
    ["--key", "--random"],
    ["--random", "--length", "7"],
    ["--random", "--length", "65"],
    ["--random", "--no-upper", "--no-lower", "--no-digits"],
    ["--diceware", "--words", "9"],
    ["--combo", "--parts", "noun,bogus"],
    ["--combo", "--parts", ","],
    ["--key", "--bits", "100"],
    ["--codename", "--count", "0"],
    ["--codename", "--count", "21"],
    ["--codename", "--type", "bogus"],
    ["--codename", "--case", "camel"],
    ["--key", "--count", "2"],
    ["--codename", "--sep", "-"],
])
def test_invalid_args_exit_2(capsys: pytest.CaptureFixture[str], args: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.run(args)
    assert exc.value.code == 2
    assert capsys.readouterr().out == ""


def test_quiet_prints_only_the_value(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.run(["--key", "--quiet"]) == 0
    out, err = capsys.readouterr()
    assert re.fullmatch(r"[0-9a-f]{64}\n", out)
    assert err == ""


def test_copy_keeps_the_value_off_stdout(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    copied: list[str] = []
    monkeypatch.setattr(pyperclip, "copy", copied.append)
    out, err = _run(capsys, "--key", "--copy")
    assert out == ""
    assert re.fullmatch(r"[0-9a-f]{64}", copied[0])
    assert copied[0] not in err
    assert err.endswith("| copied to clipboard")


def test_copy_joins_codenames_with_newlines(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    copied: list[str] = []
    monkeypatch.setattr(pyperclip, "copy", copied.append)
    out, err = _run(capsys, "--codename", "--count", "3", "--copy", "--quiet")
    assert out == "" and err == ""
    assert len(copied[0].split("\n")) == 3


def test_copy_without_clipboard_exits_1_and_prints_no_value(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_clipboard(text: str) -> None:
        raise pyperclip.PyperclipException("no clipboard")

    monkeypatch.setattr(pyperclip, "copy", no_clipboard)
    assert cli.run(["--key", "--copy"]) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "no clipboard available" in err


def test_terminal_value_is_not_indented(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # A line select in the terminal must not pick up leading spaces with the secret.
    monkeypatch.setattr(Console, "is_terminal", property(lambda self: True))
    assert cli.run(["--key"]) == 0
    out = re.sub(r"\x1b\[[0-9;]*m", "", capsys.readouterr().out)
    assert re.fullmatch(r"[0-9a-f]{64}\n", out)


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.run(["--version"])
    assert exc.value.code == 0
    assert re.fullmatch(r"keyrex \d+\.\d+\.\d+\n", capsys.readouterr().out)


@pytest.mark.parametrize("args", [["--quiet"], ["--copy"]])
def test_output_flags_need_a_mode(capsys: pytest.CaptureFixture[str], args: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.run(args)
    assert exc.value.code == 2
