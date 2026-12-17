# Command line

File: `src/keyrex/cli.py`. `pyproject.toml` points the `keyrex` command at `keyrex.cli:main`.

- `main()`: with no arguments, open the UI (`KeyrexApp().run()`). Otherwise
  `sys.exit(run(sys.argv[1:]))`. Import `keyrex.app` inside `main()`, only when the UI opens, so
  command-line runs do not load Textual.
- `run(argv: list[str]) -> int`: parse, generate one result, print it, return 0. Argument errors
  exit with status 2 through argparse.
- `python -m keyrex.cli` must also work.

## Options

Use `argparse` with `prog="keyrex"`. Exact help text is in `verify/golden/cli-help.json`.
`MODES = ("phrase", "random", "diceware", "combo", "key", "codename")`.

The mode flags (`--phrase` to `--codename`) are a mutually exclusive, optional group. They store
the mode name. The other options are in these argument groups, in this order:

| Group | Options |
|---|---|
| phrase options | `--num`, `--sym` |
| random options | `--upper`, `--lower`, `--digits`, `--symbols`, `--length N` |
| diceware options | `--words N` |
| combo options | `--parts LIST` |
| shared options | `--cap`, `--sep S` |
| key options | `--bits {128,192,256,512}`, `--format {hex,base64}` |
| codename options | `--type` (one of `KINDS`), `--count N`, `--case` (one of `CASES`) |

On/off options use `argparse.BooleanOptionalAction`, so each has a `--no-` form. Use
the class as it is; it adds nothing to the help text. `N` options and
`--bits` are integers. Leave argparse's prefix matching on (`--dice` works).

Every option has the parser default `None`. This lets the program see which options the user typed.
Each mode then accepts only its own options and fills in its own defaults:

| Mode | Accepted options and defaults |
|---|---|
| `phrase` | `cap` on, `num` on, `sym` off |
| `random` | `upper` on, `lower` on, `digits` on, `symbols` off, `length` 20 |
| `diceware` | `words` 6, `sep` one space |
| `combo` | `parts` `adjective,noun,number,symbol`, `sep` `-`, `cap` off |
| `key` | `bits` 256, `format` `hex` |
| `codename` | `type` `pair`, `count` 1, `case` `title` |

## Errors

Report with `parser.error(...)`: usage and message on stderr, nothing on stdout, exit status 2.
Check in this order.

| Condition | Message |
|---|---|
| No mode | `choose a mode: --phrase, --random, --diceware, --combo, --key, --codename` |
| Option of another mode | `not valid with --{mode}: {flags, sorted, joined with ", "}` (always the `--name` form, never `--no-name`) |
| random, length not 8 to 64 | `--length must be from 8 to 64` |
| random, all classes off | `--random needs at least one character class` |
| diceware, words not 4 to 8 | `--words must be from 4 to 8` |
| combo, unknown or no parts | `--parts must be a comma-separated list from noun,verb,adjective,number,symbol,letters`, then, if there are unknown names, ` (unknown: a,b)` |
| codename, count not 1 to 20 | `--count must be from 1 to 20` |

For `--parts`, strip spaces around names and ignore empty items. Names can repeat.

## Output

The summary goes to stderr and the value to stdout, so `keyrex --key | clip` copies only the value.

Use one Rich `Console` for each stream with `highlight=False, soft_wrap=True`. Rich then drops
color when the stream is not a terminal or `NO_COLOR` is set.

**stderr**, always: an empty line, then the summary line:

```
  key | 256-bit | hex | 256 bits (Very strong)
```

It is two spaces, the mode, the settings and the strength, separated by ` | `. Strength is
`{round(entropy)} bits ({label})`.

| Mode | Settings |
|---|---|
| `phrase` | `cap on`, `number on`, `symbol off` |
| `random` | `length 20`, `upper,lower,digits` (enabled classes, no spaces) |
| `diceware` | `6 words`, `sep " "` |
| `combo` | `adjective,noun,number,symbol`, `sep "-"`, `cap off` |
| `key` | `256-bit`, `hex` |
| `codename` | type, case, `1 name` or `4 names`. No strength. |

Styles: mode `bold cyan`; separators `dim`; strength `bold red` (bad), `yellow` (mid) or
`bold green` (good); settings have no style.

**stdout** depends on whether stdout is a terminal (`Console.is_terminal`):

- Not a terminal: the value and a newline, nothing else. Use plain `print`.
- A terminal: an empty line on stderr, the value on stdout with a two-space indent in `bold`,
  flush stdout, then an empty line on stderr.

`codename` prints one name per line in the same two ways. Names come from
`codenames.generate(type, count)` and `format_name`.
