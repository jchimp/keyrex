# Rebuild Keyrex

Keyrex is a Python terminal program that generates passwords, passphrases, encryption keys and
code names, and estimates password strength. It has two faces: a full-screen text UI (Textual)
and a one-shot command line. This folder has everything needed to rebuild it with the same
functions, features and UI. You do not need the original source.

## What is in this folder

| Path | Use |
|---|---|
| `01-core-logic.md` | Generators, strength analyzer, code name rules. No UI. |
| `02-cli.md` | Command-line options, output format, errors |
| `03-tui.md` | Screen layout, widgets, keys, behavior |
| `assets/` | Files to copy byte for byte (see below) |
| `verify/verify.py` | Compares your build with recorded output of the original |
| `verify/golden/` | The recorded output: CLI results, analyzer results, 30 screens at two sizes |
| `verify/screenshots/` | The main screens as SVG pictures, for people |

## Target layout

Copy the assets. Do not retype them: one changed word changes entropy values and output.

| Asset | Destination |
|---|---|
| `pyproject.toml` | `pyproject.toml` |
| `uv.lock` | `uv.lock` |
| `app.tcss` | `src/keyrex/app.tcss` |
| `codenames.toml` | `src/keyrex/data/codenames.toml` |
| `eff_large_wordlist.txt` | `src/keyrex/data/eff_large_wordlist.txt` |
| `builtin_words.py` | Put its contents into `src/keyrex/generators.py` (do not ship it as a module) |

Files you write:

| File | Contents |
|---|---|
| `src/keyrex/__init__.py` | Docstring and `__version__ = "0.1.0"` |
| `src/keyrex/generators.py` | `01-core-logic.md`, parts 1 and 2 |
| `src/keyrex/codenames.py` | `01-core-logic.md`, part 3 |
| `src/keyrex/cli.py` | `02-cli.md`; also the program entry point |
| `src/keyrex/app.py` | `03-tui.md` |
| `tests/` | pytest tests for the rules in these documents |
| `README.md` | Install and use. It must exist, because `pyproject.toml` names it and the build fails without it. |

`generators.py` and `codenames.py` must not import any UI library.

## Versions

Python 3.11 or later. Use the versions in `uv.lock` (Textual 8.2.8, Rich 15.0.0, pyperclip
1.11.0). Screen output depends on the Textual version, so do not upgrade while you rebuild.
The recording was made with Python 3.13 on Windows; use 3.13 if you can, because the `--help`
layout differs between Python versions.

## Rules for the whole program

- All randomness comes from Python's `secrets` module, called as `secrets.choice(...)`,
  `secrets.randbelow(...)` and `secrets.token_bytes(...)` after `import secrets`. Never use
  `random`. Do not write `from secrets import choice`.
- Draw values in the order the documents give. The checks depend on it.
- Nothing generated or typed is written to disk or logged.
- Generated values can contain `[`. Always show them as `rich.text.Text`, never as markup.
- Read data files with `importlib.resources`, so they work from an installed wheel.
- Copy UI strings exactly, including `—`, `–`, `·`, `×`, `…` and the British spelling "analyse".
- Names of modules, functions, classes and widget ids in these documents are part of the contract.

## Build order

1. Copy the assets, write `__init__.py` and a README, run `uv sync --frozen`.
2. `generators.py`, then `codenames.py`.
3. `cli.py`.
4. `app.py`.
5. Tests.

## Done means

```sh
uv run python <this folder>/verify/verify.py    # "65 of 65 match"
uv run pytest
uv tool install . && keyrex --key && keyrex     # works when installed; the last opens the UI
```

`verify.py` prints `DIFFERS` with a file name for each mismatch and saves your output in
`verify-actual/`. Diff that against `verify/golden/`. In the screen files, the first part is the
text and the part after `=== styles ===` is colors, as `row:first_column-last_column style`.
Checkbox state shows only in the styles, because Textual draws `X` in both states.

Do not edit `verify.py` or `golden/` to get a match. If a document and the golden output
disagree, the golden output is right; report the disagreement.

## Keep these quirks

They look like bugs, but they are in the original. Keep them.

1. Strength labels use exact entropy, but the number shown is rounded. 44.6 bits shows as
   `Weak · 45 bits`, although 45 is the lower limit of "Fair".
2. The plural in a crack time depends on the exact value, not the rounded one. 1.6 days shows as
   `2 day`, 50 days as `2 month`, 1.96 years as `2.0 year`.
3. A time just below a limit can round up to it: 59.7 seconds is `60 sec`, 23.9 hours is `24 hr`.
4. The Codename tab says "Enter or click a name to copy it". A click on a cell that is not
   highlighted only moves the highlight. A click on the highlighted cell copies it.
5. The fourth tab is titled "Combination", but its history entries say "Combo".
6. Copying a code name adds it to history. Generating code names does not. All other generator
   tabs add to history on generate and not on copy.
7. "Clear parts" does not clear the last combination result. You can still copy it.
8. An option error names the positive flag, even if the user typed the `--no-` form.
