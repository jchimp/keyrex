# Terminal UI

File: `src/keyrex/app.py`, class `KeyrexApp(App[None])`, stylesheet `app.tcss` (an asset; copy it).
Look at `verify/screenshots/` or the `.txt` screens in `verify/golden/` first.

- `TITLE = "KEYREX"`, `SUB_TITLE = "Tiny arms. Massive entropy."`, `CSS_PATH = "app.tcss"`
- Textual's default dark theme, command palette (`ctrl+p`) and `ctrl+q` to quit stay on.
- `main()` runs the app, and `python -m keyrex.app` works.

## Layout

From top to bottom: `Header`, `TabbedContent` (`id="tabs"`, starts on `phrase`), history panel,
`Footer`. The content of each `TabPane` is inside a `VerticalScroll`.

In this document, `.name` is a CSS class and `#name` is an id. "On" and "off" are checkbox
defaults. All `Select` widgets have `allow_blank=False`.

### Shared result block

Five tabs end with this block. `{key}` is the tab id.

```
Static "—"                          #{key}-result .result
Vertical                            #{key}-strength .strength      (hidden at start)
  Label ""                          #{key}-strength-label
  ProgressBar total=128             #{key}-bar                     (no ETA, no percentage)
Horizontal .btn-row
  Button "Generate" primary         #{key}-gen
  Button "Copy"                     #{key}-copy                    (disabled at start)
```

### Tabs

Each tab starts with `Static .note` holding the note text. Rows are `Horizontal .opt-row`. Text
before a field is `Label .field-label`.

**`phrase`, title "1 Phrase".** Note: `Memorable adjective + noun. Short enough to type from memory.`

- Row: Checkbox `Capitalize` `#phrase-cap` on; `Append number` `#phrase-num` on; `Append symbol`
  `#phrase-sym` off
- Result block

**`random`, title "2 Random".** Note: `Uniform draws from the selected character set.`

- Row: Checkbox `Uppercase A-Z` `#random-upper` on; `Lowercase a-z` `#random-lower` on;
  `Digits 0-9` `#random-digits` on; `Symbols !@#…` `#random-symbols` off
- Row: label `Length (8–64)`; Input `#random-length`, value `20`, `type="integer"`, validator
  `Number(minimum=8, maximum=64)`
- Result block

**`diceware`, title "3 Diceware".** Note: `EFF Large Wordlist · 7776 words · 12.9 bits/word.`

- Row: label `Words`; Select `#diceware-count`, values 4 to 8, default 6, option text
  `{n} words (~{round(n * 12.925)} bits)`; label `Separator`; Select `#diceware-sep`: `Space` (one
  space, default), `Hyphen` (`-`), `Dot` (`.`), `None` (empty string)
- Result block

**`combo`, title "4 Combination".** Note: `Compose a structure, then fill it. Click a part to remove it.`

- Row: six Buttons `.small`, one for each of `COMBO_PARTS` in order: text `+ Noun`, `+ Verb` and
  so on, ids `#add-noun`, `#add-verb` and so on
- `Horizontal #combo-parts`, filled at run time
- Row: label `Separator`; Input `#combo-sep`, value `-`, `max_length=5`; Checkbox
  `Capitalize words` `#combo-cap` off; Button `Clear parts` `#combo-clear .small`
- Result block

**`key`, title "5 Key".** Note: `Raw CSPRNG bytes. This is key material, not a password.`

- Row: label `Key size`; Select `#key-bits`: `128-bit (AES-128)`, `192-bit (AES-192)`,
  `256-bit (AES-256)`, `512-bit`, integer values, default 256; label `Encoding`; Select
  `#key-format`: `Hex` (`hex`, default), `Base64` (`base64`)
- Result block

**`codename`, title "6 Codename".** Note:
`Rule-checked names for projects and ops. Labels, not passwords. Enter or click a name to copy it.`

- Row: label `Case`; Select `#codename-case`: `Title Case` (`title`, default), `UPPER` (`upper`),
  `lower` (`lower`), `kebab-case` (`kebab`)
- DataTable `#codename-table`, `cursor_type="cell"`, zebra stripes, columns from `KIND_LABELS` in
  `KINDS` order
- `Horizontal .btn-row` with only Button `Generate` `#codename-gen`, primary. No Copy button, no
  strength bar.

**`checker`, title "7 Strength".** Note:
`Analysed in memory. Never stored, logged, or added to history.`

- Row: Input `#checker-input`, `password=True`, placeholder `Paste a password to analyse`; Button
  `Show` `#checker-toggle .small`; Button `Clear` `#checker-clear .small`
- `Vertical #checker-strength .strength` with `#checker-strength-label` and `#checker-bar`, the same
  as in the result block
- Static `#checker-composition`, empty
- DataTable `#checker-crack`, `cursor_type="none"`, zebra stripes, columns `Scenario`, `Assumes`,
  `Expected time` (hidden at start)
- Static `#checker-warnings`, empty

### History panel

```
Vertical #history
  Horizontal #history-head
    Label "Recent output · memory only · Enter to copy"   #history-title
    Button "Clear" compact                                #history-clear
  DataTable #history-table      cursor_type="row", zebra stripes, columns Type, Value
```

### On mount

1. Set `compact = True` on every Button, Select, Input and Checkbox, except those directly inside
   `.btn-row`. Compact controls are one row high, so the tabs fit without scrolling.
2. Add the table columns.
3. Hide every `.strength` box and `#checker-crack` (`display = False`).
4. Draw the empty combination parts (see below). An empty history is a table with no rows and no
   placeholder text.

## Keys

In this order, because the footer shows them in it:

| Key | Action name | Footer text |
|---|---|---|
| `g` | `generate` | `Generate` |
| `c` | `copy` | `Copy` |
| `h` | `cycle_history` | `History size` |
| `ctrl+l` | `clear_history` | `Clear history` |
| `q` | `quit` | `Quit` |
| `1` to `7` | `show_tab('{tab id}')` | not shown |

Tab order is `phrase, random, diceware, combo, key, codename, checker`. These are normal bindings
without priority, so a focused text field receives the letters and digits instead.

## Behavior

### Generate (`g`, or the Generate button of a tab)

`g` acts on the active tab, also when the history panel covers it.

- `phrase`, `random`, `diceware`, `combo`, `key`: read the widgets and call the matching function
  from `generators`. Then store the value as the tab's result, show it in `#{key}-result`, enable
  `#{key}-copy`, update the strength box, and add the value to history.
- `random` with an invalid length: toast `Length must be a whole number from 8 to 64.` (error).
  Nothing else changes. With all four classes off, it generates lowercase letters and gives no
  message. (The command line reports an error for this.)
- `combo` with no parts: toast `Add at least one part first.` (warning). Nothing else changes.
- `codename`: call `generate_all()`, keep the word tuples, and fill the table: four rows, one
  column for each kind. Focus the table. Nothing goes to history.
- `checker`: does nothing.

Changing an option never generates a new value.

### Strength box

Show the box. Set its classes to exactly `strength s-{severity}`, which the stylesheet colors. Label
text: `{label} · {round(entropy)} bits`. Progress: entropy, limited to the range 2 to 128.

### Copy (`c`, the Copy button, or Enter)

- `c` on the first five tabs, or the Copy button: copy the tab's last result. Without one, toast
  `Nothing generated yet.` (warning).
- `c` on `codename`, or `DataTable.CellSelected` in the table: copy the highlighted cell as shown,
  and add it to history. Without names, the same warning toast.
- `c` on `checker`: does nothing.
- `DataTable.RowSelected` in the history table: copy that value. It is not added again.

To copy, call `pyperclip.copy(text)` (after `import pyperclip`), then toast `Copied to clipboard.`
If it raises `pyperclip.PyperclipException`, call the app's `copy_to_clipboard(text)` and toast
`Sent to terminal clipboard (OSC 52).` Both toasts have the default severity. Never clear the
clipboard.

### History

- A list in memory, newest first, at most 10 entries of (type, value). Types: `Phrase`, `Random`,
  `Diceware`, `Combo`, `Key`, `Codename`. Strength checker input is never added.
- `ctrl+l` or the Clear button empties it and shows the toast `History cleared.`
- `h` cycles the size: normal, tall, full, normal. Set exactly one of the classes `history-normal`,
  `history-tall`, `history-full` on the screen; the stylesheet does the rest. At start, none is set
  and the size counts as normal, so the first `h` gives tall.
  Changing to full also focuses the history table.
- The keys `1` to `7` in full size first go back to normal, then show the tab.

### Combination parts

- A `+` button adds its part to the end. Parts can repeat, without a limit.
- Draw the parts in `#combo-parts` as compact Buttons with classes `small combo-chip`, text
  `{part} ×` in lowercase, and the index in `name`. Pressing one removes that part.
- With no parts, show `Static .note`: `Add parts above to build a structure.`
- `Clear parts` removes all parts. The last result stays.

### Code name case

Changing `#codename-case` shows the same names in the new case and draws no new ones. The
highlight goes back to the first cell and the table gets focus. With no names, nothing happens and
focus does not move (Textual also sends this event at start).

### Strength checker

Update on each change of `#checker-input`.

- Empty: hide the strength box and the table, clear both text areas.
- Otherwise call `analyze_password` and show:
  - The strength box, from `entropy`.
  - `#checker-composition`, one `Text` with base style `bold`: `COMPOSITION` and two spaces; then
    the tags `[lower]`, `[UPPER]`, `[digits]`, `[symbols]`, `[space]`, `[extended]`, each with one
    trailing space, in `green` if present and `dim` if not; then
    ` pool {pool} · {length} characters` (it starts with a space) in `dim`.
  - `#checker-crack`, one row for each scenario: label; context in `dim`; time, right-justified, in
    the style for its tier.
  - `#checker-warnings`, one `Text` with base style `bold`: `OBSERVATIONS` and a newline, then
    `• {text}` and a newline for each observation, in the style for its level. Empty if there are
    no observations.

| Tier | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| Style | `bold red` | `red` | `yellow` | `green` | `green` | `bold green` |

| Level | `bad` | `warn` | `info` |
|---|---|---|---|
| Style | `bold red` | `yellow` | `cyan` |

The `Show` button toggles password masking; its text is `Show` when masked and `Hide` when visible.
`Clear` empties the field and does not change masking.
