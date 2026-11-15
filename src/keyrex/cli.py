"""One-shot command-line mode: `keyrex --<mode> [options]` prints one value and exits.

With no arguments, `keyrex` opens the TUI instead. The settings summary goes to stderr so that
piping or `$(keyrex --key)` captures only the value.
"""

from __future__ import annotations

import argparse
import sys

from rich.console import Console
from rich.text import Text

from keyrex import codenames as cn
from keyrex import generators as g

MODES = ("phrase", "random", "diceware", "combo", "key", "codename")

# Keyed by the class from g.strength_info(); same colors as the TUI meter.
STRENGTH_STYLES = {"bad": "bold red", "mid": "yellow", "good": "bold green"}

# Option dests each mode accepts. Every option defaults to None so we can tell which ones the
# user actually passed, reject ones that don't fit the mode, and fill per-mode defaults (`--sep`
# and `--cap` mean different things on different modes).
MODE_OPTIONS = {
    "phrase": {"cap", "num", "sym"},
    "random": {"upper", "lower", "digits", "symbols", "length"},
    "diceware": {"words", "sep"},
    "combo": {"parts", "sep", "cap"},
    "key": {"bits", "format"},
    "codename": {"type", "count", "case"},
}

# Defaults mirror the TUI widgets in app.py.
DEFAULTS = {
    "phrase": {"cap": True, "num": True, "sym": False},
    "random": {"upper": True, "lower": True, "digits": True, "symbols": False, "length": 20},
    "diceware": {"words": 6, "sep": " "},
    "combo": {"parts": "adjective,noun,number,symbol", "sep": "-", "cap": False},
    "key": {"bits": 256, "format": "hex"},
    "codename": {"type": "pair", "count": 1, "case": "title"},
}

CODENAME_MAX_COUNT = 20

ALL_OPTIONS = set().union(*MODE_OPTIONS.values())


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser.

    Returns:
        The configured parser.
    """
    parser = argparse.ArgumentParser(
        prog="keyrex",
        description="Password, passphrase and key generator. Run with no arguments for the TUI.",
        epilog="The settings summary is written to stderr; only the value goes to stdout.",
    )
    modes = parser.add_mutually_exclusive_group()
    for mode in MODES:
        help_text = ("generate code names (labels, not secrets)" if mode == "codename"
                     else f"generate a {mode} value")
        modes.add_argument(f"--{mode}", dest="mode", action="store_const", const=mode,
                           help=help_text)

    bool_opt = argparse.BooleanOptionalAction
    phrase = parser.add_argument_group("phrase options")
    phrase.add_argument("--num", action=bool_opt, help="append a number (default: on)")
    phrase.add_argument("--sym", action=bool_opt, help="append a symbol (default: off)")

    rand = parser.add_argument_group("random options")
    rand.add_argument("--upper", action=bool_opt, help="include A-Z (default: on)")
    rand.add_argument("--lower", action=bool_opt, help="include a-z (default: on)")
    rand.add_argument("--digits", action=bool_opt, help="include 0-9 (default: on)")
    rand.add_argument("--symbols", action=bool_opt, help="include symbols (default: off)")
    rand.add_argument("--length", type=int, metavar="N", help="length, 8-64 (default: 20)")

    dice = parser.add_argument_group("diceware options")
    dice.add_argument("--words", type=int, metavar="N", help="word count, 4-8 (default: 6)")

    combo = parser.add_argument_group("combo options")
    combo.add_argument("--parts", metavar="LIST",
                       help=f"comma-separated parts from {','.join(g.COMBO_PARTS)} "
                            f"(default: {DEFAULTS['combo']['parts']})")

    shared = parser.add_argument_group("shared options")
    shared.add_argument("--cap", action=bool_opt,
                        help="capitalize words (default: on for phrase, off for combo)")
    shared.add_argument("--sep", metavar="S",
                        help='separator (default: " " for diceware, "-" for combo)')

    key = parser.add_argument_group("key options")
    key.add_argument("--bits", type=int, choices=(128, 192, 256, 512),
                     help="key size (default: 256)")
    key.add_argument("--format", choices=("hex", "base64"), help="encoding (default: hex)")

    code = parser.add_argument_group("codename options")
    code.add_argument("--type", choices=cn.KINDS, help="name style (default: pair)")
    code.add_argument("--count", type=int, metavar="N",
                      help=f"how many names, 1-{CODENAME_MAX_COUNT} (default: 1)")
    code.add_argument("--case", choices=cn.CASES, help="letter case (default: title)")
    return parser


def _flag(dest: str) -> str:
    return f"--{dest}"


def _onoff(flag: bool) -> str:
    return "on" if flag else "off"


def resolve_options(parser: argparse.ArgumentParser, ns: argparse.Namespace) -> dict[str, object]:
    """Check passed options fit the mode and merge them over the mode's defaults.

    Args:
        parser: Parser used to report errors (exits with status 2).
        ns: Parsed arguments.

    Returns:
        The full option set for the chosen mode.
    """
    passed = {d for d in ALL_OPTIONS if getattr(ns, d) is not None}
    if ns.mode is None:
        parser.error(f"choose a mode: {', '.join(map(_flag, MODES))}")
    wrong = passed - MODE_OPTIONS[ns.mode]
    if wrong:
        parser.error(f"not valid with --{ns.mode}: {', '.join(sorted(map(_flag, wrong)))}")

    opts = dict(DEFAULTS[ns.mode])
    opts.update({d: getattr(ns, d) for d in passed})

    if ns.mode == "random":
        if not 8 <= opts["length"] <= 64:  # type: ignore[operator]
            parser.error("--length must be from 8 to 64")
        if not any(opts[c] for c in ("upper", "lower", "digits", "symbols")):
            parser.error("--random needs at least one character class")
    elif ns.mode == "diceware":
        if not 4 <= opts["words"] <= 8:  # type: ignore[operator]
            parser.error("--words must be from 4 to 8")
    elif ns.mode == "combo":
        parts = [p.strip() for p in str(opts["parts"]).split(",") if p.strip()]
        bad = [p for p in parts if p not in g.COMBO_PARTS]
        if not parts or bad:
            parser.error(f"--parts must be a comma-separated list from "
                         f"{','.join(g.COMBO_PARTS)}" + (f" (unknown: {','.join(bad)})"
                                                         if bad else ""))
        opts["parts"] = parts
    elif ns.mode == "codename":
        if not 1 <= opts["count"] <= CODENAME_MAX_COUNT:  # type: ignore[operator]
            parser.error(f"--count must be from 1 to {CODENAME_MAX_COUNT}")
    return opts


def generate(mode: str, opts: dict[str, object]) -> tuple[g.GenResult, list[str]]:
    """Run the generator for a mode.

    Args:
        mode: One of MODES.
        opts: Resolved options from resolve_options().

    Returns:
        The result and the settings to show in the summary line.
    """
    o = opts
    if mode == "phrase":
        res = g.simple_phrase(bool(o["cap"]), bool(o["num"]), bool(o["sym"]))
        settings = [f"cap {_onoff(bool(o['cap']))}", f"number {_onoff(bool(o['num']))}",
                    f"symbol {_onoff(bool(o['sym']))}"]
    elif mode == "random":
        classes = [c for c in ("upper", "lower", "digits", "symbols") if o[c]]
        res = g.true_random(bool(o["upper"]), bool(o["lower"]), bool(o["digits"]),
                            bool(o["symbols"]), int(o["length"]))  # type: ignore[call-overload]
        settings = [f"length {o['length']}", ",".join(classes)]
    elif mode == "diceware":
        res = g.diceware(int(o["words"]), str(o["sep"]))  # type: ignore[call-overload]
        settings = [f"{o['words']} words", f'sep "{o["sep"]}"']
    elif mode == "combo":
        parts = list(o["parts"])  # type: ignore[call-overload]
        res = g.combination(parts, str(o["sep"]), bool(o["cap"]))
        settings = [",".join(parts), f'sep "{o["sep"]}"', f"cap {_onoff(bool(o['cap']))}"]
    else:
        res = g.encryption_key(int(o["bits"]), str(o["format"]))  # type: ignore[call-overload]
        settings = [f"{o['bits']}-bit", str(o["format"])]
    return res, settings


def run(argv: list[str]) -> int:
    """Parse arguments, generate one value, and print it.

    Args:
        argv: Arguments without the program name.

    Returns:
        Process exit status.
    """
    parser = build_parser()
    ns = parser.parse_args(argv)
    opts = resolve_options(parser, ns)
    if ns.mode == "codename":
        print_codenames(opts)
        return 0
    res, settings = generate(ns.mode, opts)
    print_result(ns.mode, settings, res)
    return 0


def print_result(mode: str, settings: list[str], res: g.GenResult) -> None:
    """Print the summary to stderr and the value to stdout.

    Rich drops color when a stream is not a terminal or NO_COLOR is set. The value gets indent
    and style only on a terminal, so a piped value is exactly the secret plus a newline.

    Args:
        mode: The mode that ran.
        settings: Resolved settings from generate().
        res: The generated value.
    """
    label, cls = g.strength_info(res.entropy)
    err = Console(stderr=True, highlight=False, soft_wrap=True)
    out = Console(highlight=False, soft_wrap=True)

    summary = Text("  ")
    summary.append(mode, style="bold cyan")
    for s in [*settings, f"{round(res.entropy)} bits ({label})"]:
        summary.append(" | ", style="dim")
        summary.append(s, style=STRENGTH_STYLES[cls] if s.endswith(f"({label})") else "")
    err.print()
    err.print(summary)

    if out.is_terminal:
        err.print()
        # Text, not markup: symbols like "[" would otherwise be parsed as Rich markup.
        out.print(Text(f"  {res.value}", style="bold"))
        out.file.flush()
        err.print()
    else:
        print(res.value)


def print_codenames(opts: dict[str, object]) -> None:
    """Print a code name summary to stderr and the names to stdout, one per line.

    No strength figure: code names are labels, not secrets.

    Args:
        opts: Resolved codename options from resolve_options().
    """
    kind, case = str(opts["type"]), str(opts["case"])
    count = int(opts["count"])  # type: ignore[call-overload]
    names = [cn.format_name(n, kind, case) for n in cn.generate(kind, count)]

    err = Console(stderr=True, highlight=False, soft_wrap=True)
    out = Console(highlight=False, soft_wrap=True)
    summary = Text("  ")
    summary.append("codename", style="bold cyan")
    for s in (kind, case, f"{count} name{'s' if count != 1 else ''}"):
        summary.append(" | ", style="dim")
        summary.append(s)
    err.print()
    err.print(summary)

    if out.is_terminal:
        err.print()
        for name in names:
            out.print(Text(f"  {name}", style="bold"))
        out.file.flush()
        err.print()
    else:
        print("\n".join(names))


def main() -> None:
    """Entry point for the `keyrex` console script."""
    argv = sys.argv[1:]
    if not argv:
        # Imported here so CLI runs don't pay Textual's import time.
        from keyrex.app import KeyrexApp

        KeyrexApp().run()
        return
    sys.exit(run(argv))


if __name__ == "__main__":
    main()
