"""Compare a Keyrex build with the recorded output of the reference build.

Run from the root of the project under test:

    uv run python <this folder>/verify.py            # compare with golden/
    uv run python <this folder>/verify.py --write    # record golden/ (reference build only)

The script replaces `secrets` with a fixed sequence and the clipboard with a list, so output is
repeatable and your real clipboard is not touched. On a mismatch, the actual output is saved in
./verify-actual/ for diffing.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import io
import json
import os
import secrets
import sys
from collections.abc import Callable
from pathlib import Path

# Set before Keyrex, Rich or Textual are imported: they read some of these at import time.
for _name in ("NO_COLOR", "FORCE_COLOR", "TTY_COMPATIBLE", "TTY_INTERACTIVE", "LINES",
              "TEXTUAL_THEME"):
    os.environ.pop(_name, None)
os.environ.update(COLUMNS="100", TERM="xterm-256color", COLORTERM="truecolor",
                  TEXTUAL_ANIMATIONS="none", TEXTUAL_COLOR_SYSTEM="truecolor")

GOLDEN = Path(__file__).resolve().parent / "golden"
ACTUAL = Path.cwd() / "verify-actual"
PY = f"{sys.version_info.major}.{sys.version_info.minor}"


class Sequence:
    """Repeatable replacement for the parts of `secrets` that Keyrex uses."""

    def __init__(self) -> None:
        self.reset("")

    def reset(self, seed: str) -> None:
        self.seed, self.n = seed, 0

    def _block(self) -> bytes:
        self.n += 1
        return hashlib.sha256(f"{self.seed}:{self.n}".encode()).digest()

    def randbelow(self, n: int) -> int:
        return int.from_bytes(self._block()) % n

    def choice(self, seq):  # noqa: ANN001, ANN201
        return seq[self.randbelow(len(seq))]

    def token_bytes(self, n: int) -> bytes:
        return b"".join(self._block() for _ in range(n // 32 + 1))[:n]


SEQ = Sequence()
secrets.choice, secrets.randbelow, secrets.token_bytes = (
    SEQ.choice, SEQ.randbelow, SEQ.token_bytes)

import pyperclip  # noqa: E402

CLIPBOARD: list[str] = []
pyperclip.copy = CLIPBOARD.append

# ─── CLI ─────────────────────────────────────────────────────────────────────

CLI_CASES = [
    "--phrase", "--phrase --no-cap --no-num --sym", "--random",
    "--random --length 32 --symbols --no-upper", "--diceware", "--diceware --words 4 --sep .",
    "--diceware --sep=", "--combo",
    "--combo --parts noun,verb,adjective,number,symbol,letters --sep _ --cap",
    "--combo --parts number", "--key", "--key --bits 128 --format base64", "--key --bits 512",
    "--codename", "--codename --type single --count 3 --case upper",
    "--codename --type compound --count 20", "--codename --type operation --count 4 --case kebab",
    "--codename --case lower", "--dice",
    # Errors
    "--length 30", "--key --length 30", "--phrase --no-upper --sep -", "--key --random",
    "--random --length 7", "--random --no-upper --no-lower --no-digits", "--diceware --words 9",
    "--combo --parts noun,bogus", "--combo --parts ,", "--key --bits 100",
    "--codename --count 21", "--codename --case camel", "--random --length x", "--bogus",
]


def run_cli(argv: list[str]) -> dict[str, object]:
    from keyrex import cli

    SEQ.reset("cli " + " ".join(argv))
    out, err, code = io.StringIO(), io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.run(argv)
        except SystemExit as exc:
            code = exc.code
    return {"exit": code, "stdout": out.getvalue(), "stderr": err.getvalue()}


def check_cli() -> dict[str, object]:
    import rich.console

    results: dict[str, object] = {c: run_cli(c.split()) for c in CLI_CASES}
    # Same commands as seen on a color terminal (indent, blank lines, styles).
    rich.console.detect_legacy_windows = lambda: False
    os.environ["FORCE_COLOR"] = "1"
    for case in ("--phrase", "--random", "--diceware", "--key", "--codename --count 2"):
        results[f"[terminal] {case}"] = run_cli(case.split())
    del os.environ["FORCE_COLOR"]
    for value in results.values():
        # The usage block is laid out by argparse and changes between Python versions.
        if value["exit"] == 2:
            value["stderr"] = value["stderr"].strip().splitlines()[-1]
    return results


def check_help() -> dict[str, object]:
    return {"python": PY, **run_cli(["--help"])}


# ─── Analyzer and code names ─────────────────────────────────────────────────

PASSWORDS = [
    "", "a", "aa", " ", "\t", "é", "Ab1!", "12345678", "password123", "PASSWORD123", "passw0rd",
    "aaaaaaaaaa", "abcabcabc", "racecar", "Racecar", "hunter2", "correct horse battery staple",
    "Xk9#mQ2$vL7&pR4!", "ALLUPPERCASE", "qwertyuiop", "11111111111111111111", "日本語テスト",
    "monkeydragon12", "x1y2z3" * 60,
    # More distinct characters than the estimated pool, with one repeat.
    "".join(chr(0x4E00 + i) for i in range(70)) + chr(0x4E00),
]
DURATIONS = [
    0.0, 0.99, 1, 9.4, 9.6, 10, 59.7, 60, 3599, 3600, 86399, 86400, 138240, 172800, 2583360,
    2592000, 4320000, 5184000, 31527360, 31536000, 60480000, 63115200, 314313696, 315576000,
    31548132720, 31557600000, 78894000000000, 3.2e16, 3.2e19, 3.2e22, 1e30, 1.1e30, float("inf"),
]


def check_logic() -> dict[str, object]:
    from keyrex import codenames as cn
    from keyrex import generators as g

    passwords = {}
    for pwd in PASSWORDS:
        a = g.analyze_password(pwd)
        passwords[pwd] = a and {
            "entropy": round(a.entropy, 6), "raw_entropy": round(a.raw_entropy, 6),
            "strength": list(g.strength_info(a.entropy)), "dictionary_hit": a.dictionary_hit,
            "composition": a.composition,
            "crack_times": [[c.scenario.label, c.scenario.context, c.text, c.tier]
                            for c in a.crack_times],
            "warnings": [[w.level, w.text] for w in a.warnings],
        }
    pools = {}
    for kind in cn.KINDS:
        pool = [" ".join(n) for n in cn.candidates(kind)]
        pools[kind] = {"size": len(pool), "first": pool[:3], "last": pool[-3:],
                       "sha256": hashlib.sha256("\n".join(pool).encode()).hexdigest()}
    words = {n: {"size": len(w), "sha256": hashlib.sha256(" ".join(w).encode()).hexdigest()}
             for n, w in (("adjectives", g.ADJECTIVES), ("nouns", g.NOUNS), ("verbs", g.VERBS),
                          ("eff", g.load_eff_wordlist()))}
    return {"passwords": passwords, "codename_pools": pools, "word_lists": words,
            "durations": {str(d): list(g.format_crack_time(d)) for d in DURATIONS}}


# ─── TUI ─────────────────────────────────────────────────────────────────────


# Saved as pictures for people with --write. Not compared: the .txt dumps hold the same data.
SCREENSHOTS = ("01-start", "04-phrase-copied", "07-random-64-symbols", "09-diceware-8-dots",
               "12-combo-all-parts", "16-key-512-base64", "19-codename", "23-checker-weak",
               "25-checker-strong", "29-history-tall", "30-history-full")
screenshots: dict[str, str] = {}


def dump(strips: list) -> str:
    """Screen as plain text, then the style of every run of cells as `row:first-last style`."""
    text, styles = [], []
    for row, strip in enumerate(strips):
        text.append("".join(s.text for s in strip).rstrip())
        runs: list[list] = []
        col = 0
        for seg in strip:
            style, end = str(seg.style), col + seg.cell_length
            if runs and runs[-1][2] == style:
                runs[-1][1] = end
            elif end > col:
                runs.append([col, end, style])
            col = end
        styles += [f"{row}:{a}-{b - 1} {s}" for a, b, s in runs]
    return "\n".join([*text, "", "=== styles ===", *styles]) + "\n"


async def check_tui(size: tuple[int, int], save: Callable[[str, str], None]) -> list[object]:
    """Drive the app through every tab, saving screens and a log of state after each step."""
    from textual.widgets import Button, DataTable, Input, Select

    from keyrex.app import KeyrexApp

    SEQ.reset("tui")
    CLIPBOARD.clear()
    log: list[object] = []
    toasts: list[list[str]] = []
    app = KeyrexApp()
    real_notify = app.notify

    def notify(message: str, *args: object, **kwargs: object) -> None:
        toasts.append([message, str(kwargs.get("severity", "information"))])
        real_notify(message, *args, **kwargs)

    app.notify = notify  # type: ignore[method-assign]
    app.copy_to_clipboard = lambda text: CLIPBOARD.append(f"OSC52:{text}")
    tag = f"{size[0]}x{size[1]}"

    async with app.run_test(size=size, notifications=True) as pilot:
        for inp in app.query(Input):
            inp.cursor_blink = False
        for btn in app.query(Button):
            btn.active_effect_duration = 0  # the 0.2 s "pressed" look would depend on timing

        async def step(name: str, *, shot: bool = True, keep_toasts: bool = False) -> None:
            await pilot.pause()
            if not keep_toasts:
                app.clear_notifications()
            await pilot.pause()
            focused = app.focused
            log.append({
                "step": name, "focus": focused and (focused.id or type(focused).__name__),
                "toasts": toasts.copy(), "clipboard": CLIPBOARD.copy(),
                "history_rows": app.query_one("#history-table", DataTable).row_count,
            })
            toasts.clear()
            CLIPBOARD.clear()
            if shot:
                strips = app.screen._compositor.render_strips()
                save(f"{tag}-{name}.txt", dump(strips))
                if name in SCREENSHOTS and size[0] == 120:
                    screenshots[f"{name}.svg"] = app.export_screenshot()

        async def press(*keys: str) -> None:
            for key in keys:
                await pilot.press(key)
                await pilot.pause()

        def button(wid: str) -> None:
            app.query_one(f"#{wid}", Button).press()

        await step("01-start")
        await press("c")
        await step("02-copy-before-generate", shot=False)
        await press("g")
        await step("03-phrase")
        await press("c")
        await step("04-phrase-copied", keep_toasts=True)

        await press("2", "g")
        await step("05-random")
        length = app.query_one("#random-length", Input)
        length.value = "7"
        button("random-gen")
        await step("06-random-bad-length")
        length.value = "64"
        app.query_one("#random-symbols").value = True
        button("random-gen")
        await step("07-random-64-symbols")

        await press("3", "g")
        await step("08-diceware")
        app.query_one("#diceware-count", Select).value = 8
        app.query_one("#diceware-sep", Select).value = "."
        await pilot.pause()
        button("diceware-gen")
        await step("09-diceware-8-dots")

        await press("4")
        await step("10-combo-empty")
        await press("g")
        await step("11-combo-generate-empty", shot=False)
        for part in ("noun", "verb", "adjective", "number", "symbol", "letters"):
            button(f"add-{part}")
            await pilot.pause()
        await press("g")
        await step("12-combo-all-parts")
        chips = [b for b in app.query(Button) if str(b.label).endswith("×")]
        chips[1].press()
        app.query_one("#combo-sep", Input).value = "."
        app.query_one("#combo-cap").value = True
        await pilot.pause()
        button("combo-gen")
        await step("13-combo-part-removed")
        button("combo-clear")
        await step("14-combo-cleared")

        await press("5", "g")
        await step("15-key-hex")
        app.query_one("#key-bits", Select).value = 512
        app.query_one("#key-format", Select).value = "base64"
        await pilot.pause()
        button("key-gen")
        await step("16-key-512-base64")

        await press("6")
        await step("17-codename-empty")
        await press("c")
        await step("18-codename-copy-empty", shot=False)
        await press("g")
        await step("19-codename")
        await press("down", "right", "enter")
        await step("20-codename-copied")
        app.query_one("#codename-case", Select).value = "kebab"
        await step("21-codename-kebab")

        await press("7")
        await step("22-checker-empty")
        checker = app.query_one("#checker-input", Input)
        for name, pwd in (("23-checker-weak", "password123"), ("24-checker-mid", "hunter2Blue"),
                          ("25-checker-strong", "Xk9#mQ2$vL7&pR4!")):
            checker.value = pwd
            await step(name)
        button("checker-toggle")
        await step("26-checker-shown")
        await press("g", "c")
        await step("27-checker-g-and-c-do-nothing", shot=False)
        button("checker-clear")
        await step("28-checker-cleared")

        await press("h")
        await step("29-history-tall")
        await press("h")
        await step("30-history-full")
        await press("down", "enter")
        await step("31-history-copied")
        await press("1")
        await step("32-tab-key-leaves-full")
        for _ in range(12):
            await press("g")
        await step("33-history-capped-at-10")

        def no_clipboard(_: str) -> None:
            raise pyperclip.PyperclipException("none")

        pyperclip.copy = no_clipboard
        await press("c")
        await step("34-copy-osc52", shot=False)
        pyperclip.copy = CLIPBOARD.append
        await press("ctrl+l")
        await step("35-history-cleared")
    return log


# ─── Compare ─────────────────────────────────────────────────────────────────


def main() -> int:
    """Run every section and compare or record.

    Returns:
        0 if everything matches, 1 if not.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="record golden files")
    args = parser.parse_args()

    files: dict[str, str] = {}

    def add(name: str, data: object) -> None:
        files[name] = json.dumps(data, indent=1, ensure_ascii=False) + "\n"

    failed: list[str] = []

    def section(name: str, run: Callable[[], None]) -> None:
        # One broken section must not hide the results of the others.
        try:
            run()
        except Exception as exc:  # noqa: BLE001
            failed.append(f"{name} crashed: {type(exc).__name__}: {exc}")

    section("cli", lambda: add("cli.json", check_cli()))
    section("help", lambda: add("cli-help.json", check_help()))
    section("logic", lambda: add("logic.json", check_logic()))
    for size in ((120, 40), (80, 24)):
        section(f"tui {size}", lambda size=size: add(
            f"tui-log-{size[0]}x{size[1]}.json",
            asyncio.run(check_tui(size, files.__setitem__))))

    if args.write:
        if failed:
            print("\n".join(failed))
            return 1
        GOLDEN.mkdir(exist_ok=True)
        for name, text in files.items():
            (GOLDEN / name).write_text(text, encoding="utf-8", newline="\n")
        shots = GOLDEN.parent / "screenshots"
        shots.mkdir(exist_ok=True)
        for name, text in screenshots.items():
            (shots / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {len(files)} files to {GOLDEN}")
        return 0

    expected = {p.name: p.read_text(encoding="utf-8") for p in GOLDEN.iterdir()}
    if json.loads(expected["cli-help.json"])["python"] != PY:
        print("note: --help text not compared; it was recorded on another Python version")
        expected.pop("cli-help.json")
        files.pop("cli-help.json", None)
    bad = [n for n in sorted(expected) if files.get(n) != expected[n]]
    for name in bad:
        if name in files:
            ACTUAL.mkdir(exist_ok=True)
            (ACTUAL / name).write_text(files[name], encoding="utf-8", newline="\n")
        print(f"{'DIFFERS' if name in files else 'MISSING'}  {name}")
    print("\n".join(failed))
    print(f"{len(expected) - len(bad)} of {len(expected)} match")
    return 1 if bad or failed else 0


if __name__ == "__main__":
    sys.exit(main())
