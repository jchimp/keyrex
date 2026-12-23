# Keyrex (TUI)

> Tiny arms. Massive entropy.

Terminal port of the Key-Rex browser app: a password,
passphrase, and key generator built on [Textual](https://textual.textualize.io/). Randomness
comes from Python's `secrets` module.

| Tab | What it generates |
|-----|-------------------|
| **Random** | Random characters; configurable charset, length 8–64 |
| **Phrase** | Adjective+noun combos, with optional number/symbol/caps. At most 26 bits; for low-value accounts only |
| **Diceware** | EFF Large Wordlist passphrases, 4–8 words (12.925 bits/word) |
| **Combination** | Modular builder: nouns, verbs, adjectives, numbers, symbols, letters |
| **Key** | 128/192/256/512-bit key material in hex or Base64 |
| **Codename** | Rule-checked code names: single, compound, two-word, operation (4 of each) |
| **Strength** | Entropy, guessable patterns, crack-time estimates across 5 attack scenarios |

## Install

```sh
uv tool install .            # from this directory
keyrex
```

Upgrade after changes with `uv tool install --reinstall .`; remove with
`uv tool uninstall keyrex`.

## CLI

Pass a mode flag to print one value and exit. With no arguments, `keyrex` opens the TUI.

```sh
$ keyrex --key --bits 128 --format base64
key | 128-bit | base64 | 128 bits (Very strong)
5luGFboUxWxHDbVUDWPuwg==
```

The settings summary goes to stderr and the value to stdout, so `keyrex --key | clip` or
`$(keyrex --key)` captures only the value.

| Mode | Options (default) |
|------|-------------------|
| `--phrase` | `--cap/--no-cap` (on), `--num/--no-num` (on), `--sym/--no-sym` (off) |
| `--random` | `--upper`, `--lower`, `--digits` (on), `--symbols` (off), each with `--no-` form; `--length N` (20, 8–64) |
| `--diceware` | `--words N` (6, 4–8), `--sep S` (space) |
| `--combo` | `--parts LIST` (`adjective,noun,number,symbol`), `--sep S` (`-`), `--cap/--no-cap` (off) |
| `--key` | `--bits {128,192,256,512}` (256), `--format {hex,base64}` (hex) |
| `--codename` | `--type {single,compound,pair,operation}` (pair), `--count N` (1, 1–20), `--case {title,upper,lower,kebab}` (title) |

An option that does not fit the mode, such as `keyrex --key --length 30`, is an error (exit 2).

These options work with every mode:

| Option | Effect |
|--------|--------|
| `--copy` | Put the value on the clipboard and do not print it, so it stays out of the terminal scrollback. Exit 1 if no clipboard is available. |
| `--quiet` | Do not print the settings summary. |

`keyrex --version` prints the version.

## Keys

| Key | Action |
|-----|--------|
| `1`–`7` | Switch tab |
| `g` | Generate on the current tab |
| `c` | Copy the current tab's result |
| `Enter` on a history row | Copy that entry again |
| `h` | Cycle history panel size: normal → 2/3 screen → full screen |
| `ctrl+l` | Clear history |
| `q` / `ctrl+q` | Quit |

Single-letter keys don't fire while a text field has focus; press `Tab` to move focus out.

## Code names

Code names are labels, not secrets, so they get no strength score. Words and rules live in
`src/keyrex/data/codenames.toml`:

- Each adjective and noun has a tag (`motion`, `character`, `color`, `animal`, `tool`, ...).
  `[compat]` says which noun tags each adjective tag can pair with, so you get
  "Wandering Tiger" but never "Wandering Anvil".
- Two words in one name never share a root ("Stormy Storm").
- No word repeats inside one batch.
- `[blocked]` lists pairs that pass the rules but read badly.

To add words, edit the TOML. The loader rejects duplicates, unknown tags and words that are
not lowercase a-z.

## Strength estimate

The Strength tab takes the lowest of three estimates, because an attacker uses the cheapest
route:

- Character set size times length. This is right only for random characters.
- A limit for passwords made from few distinct characters ("aaaaaaaaaa").
- A pattern estimate from [zxcvbn](https://github.com/dwolfhub/zxcvbn-python), which finds
  common passwords, words, names, dates, keyboard walks and repeats. `Summer2024!` is 72 bits
  by character set and about 40 by pattern.

It is an estimate. A password that appears in a breach list can be weaker than any figure
shown. Nothing is sent anywhere; zxcvbn runs locally with bundled word lists.

## Clipboard

Uses `pyperclip` (native clipboard on Windows/macOS; `xclip`, `xsel` or `wl-copy` on Linux).
If no native clipboard is available, such as over SSH, it falls back to OSC 52, which asks the
terminal to set the clipboard. Most modern terminals support it; some need it enabled.

The clipboard is not cleared automatically, same as the web app.

## History

The last 10 generated values are kept in memory and disappear when the app exits. Nothing is
written to disk. Strength-checker input never goes into history.

## Development

```sh
uv sync
uv run pytest
uv run keyrex
```
