"""Textual UI: generator tabs, clipboard, in-memory history."""

from __future__ import annotations

import pyperclip
from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.validation import Number
from textual.widgets import (
    Button,
    Checkbox,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    ProgressBar,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from keyrex import codenames as cn
from keyrex import generators as g

# Same cap as the web app. History lives in a plain list and dies with the process; nothing is
# ever written to disk.
MAX_HISTORY = 10

# Strength bar fills at 128 bits, matching the web meter.
BAR_TOTAL = 128

# Cycled by the `h` binding; each maps to a `history-<size>` class on the Screen (see app.tcss).
HISTORY_SIZES = ("normal", "tall", "full")

TAB_IDS = ("random", "phrase", "diceware", "combo", "key", "codename", "checker")
TAB_LABELS = {
    "phrase": "Phrase", "random": "Random", "diceware": "Diceware",
    "combo": "Combo", "key": "Key", "codename": "Codename",
}

SEPARATORS = [("Space", " "), ("Hyphen", "-"), ("Dot", "."), ("None", "")]
WORD_COUNTS = [(f"{n} words (~{round(n * 12.925)} bits)", n) for n in range(4, 9)]
KEY_SIZES = [
    ("128-bit (AES-128)", 128), ("192-bit (AES-192)", 192),
    ("256-bit (AES-256)", 256), ("512-bit", 512),
]
KEY_FORMATS = [("Hex", "hex"), ("Base64", "base64")]
CODENAME_CASES = [("Title Case", "title"), ("UPPER", "upper"), ("lower", "lower"),
                  ("kebab-case", "kebab")]
LEVEL_STYLES = {"bad": "bold red", "warn": "yellow", "info": "cyan"}
TIER_STYLES = ("bold red", "red", "yellow", "green", "green", "bold green")


def result_block(key: str) -> ComposeResult:
    """Yield the shared result / strength / buttons block for a generator tab."""
    yield Static("—", id=f"{key}-result", classes="result")
    with Vertical(id=f"{key}-strength", classes="strength"):
        yield Label("", id=f"{key}-strength-label")
        yield ProgressBar(total=BAR_TOTAL, show_eta=False, show_percentage=False,
                          id=f"{key}-bar")
    with Horizontal(classes="btn-row"):
        yield Button("Generate", id=f"{key}-gen", variant="primary")
        yield Button("Copy", id=f"{key}-copy", disabled=True)


class KeyrexApp(App[None]):
    """Keyrex password and key generator."""

    TITLE = "KEYREX"
    SUB_TITLE = "Tiny arms. Massive entropy."
    CSS_PATH = "app.tcss"
    BINDINGS = [
        Binding("g", "generate", "Generate"),
        Binding("c", "copy", "Copy"),
        Binding("h", "cycle_history", "History size"),
        Binding("ctrl+l", "clear_history", "Clear history"),
        Binding("q", "quit", "Quit"),
        *(Binding(str(i + 1), f"show_tab('{t}')", show=False) for i, t in enumerate(TAB_IDS)),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.results: dict[str, str] = {}
        self.history: list[tuple[str, str]] = []
        self.combo_parts: list[str] = []
        # Kept as word tuples so a case change re-renders without drawing new names.
        self.codenames: dict[str, list[cn.Name]] = {}
        self._history_size = "normal"

    # ─── Layout ────────────────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(initial="random", id="tabs"):
            with TabPane("1 Random", id="random"), VerticalScroll():
                yield Static("Uniform draws from the selected character set.", classes="note")
                with Horizontal(classes="opt-row"):
                    yield Checkbox("Uppercase A-Z", True, id="random-upper")
                    yield Checkbox("Lowercase a-z", True, id="random-lower")
                    yield Checkbox("Digits 0-9", True, id="random-digits")
                    yield Checkbox("Symbols !@#…", False, id="random-symbols")
                with Horizontal(classes="opt-row"):
                    yield Label("Length (8–64)", classes="field-label")
                    yield Input("20", type="integer", id="random-length",
                                validators=[Number(minimum=8, maximum=64)])
                yield from result_block("random")

            with TabPane("2 Phrase", id="phrase"), VerticalScroll():
                yield Static("Memorable adjective + noun, for low-value accounts only. At most "
                             "26 bits: quick to break if the site's password database leaks.",
                             classes="note")
                with Horizontal(classes="opt-row"):
                    yield Checkbox("Capitalize", True, id="phrase-cap")
                    yield Checkbox("Append number", True, id="phrase-num")
                    yield Checkbox("Append symbol", False, id="phrase-sym")
                yield from result_block("phrase")

            with TabPane("3 Diceware", id="diceware"), VerticalScroll():
                yield Static("EFF Large Wordlist · 7776 words · 12.9 bits/word.",
                             classes="note")
                with Horizontal(classes="opt-row"):
                    yield Label("Words", classes="field-label")
                    yield Select(WORD_COUNTS, value=6, allow_blank=False, id="diceware-count")
                    yield Label("Separator", classes="field-label")
                    yield Select(SEPARATORS, value=" ", allow_blank=False, id="diceware-sep")
                yield from result_block("diceware")

            with TabPane("4 Combination", id="combo"), VerticalScroll():
                yield Static("Compose a structure, then fill it. Click a part to remove it.",
                             classes="note")
                with Horizontal(classes="opt-row"):
                    for part in g.COMBO_PARTS:
                        yield Button(f"+ {part.capitalize()}", id=f"add-{part}",
                                     classes="small")
                yield Horizontal(id="combo-parts")
                with Horizontal(classes="opt-row"):
                    yield Label("Separator", classes="field-label")
                    yield Input("-", max_length=5, id="combo-sep")
                    yield Checkbox("Capitalize words", False, id="combo-cap")
                    yield Button("Clear parts", id="combo-clear", classes="small")
                yield from result_block("combo")

            with TabPane("5 Key", id="key"), VerticalScroll():
                yield Static("Raw CSPRNG bytes. This is key material, not a password.",
                             classes="note")
                with Horizontal(classes="opt-row"):
                    yield Label("Key size", classes="field-label")
                    yield Select(KEY_SIZES, value=256, allow_blank=False, id="key-bits")
                    yield Label("Encoding", classes="field-label")
                    yield Select(KEY_FORMATS, value="hex", allow_blank=False, id="key-format")
                yield from result_block("key")

            with TabPane("6 Codename", id="codename"), VerticalScroll():
                yield Static("Rule-checked names for projects and ops. Labels, not passwords. "
                             "Enter or click a name to copy it.", classes="note")
                with Horizontal(classes="opt-row"):
                    yield Label("Case", classes="field-label")
                    yield Select(CODENAME_CASES, value="title", allow_blank=False,
                                 id="codename-case")
                yield DataTable(id="codename-table", cursor_type="cell", zebra_stripes=True)
                with Horizontal(classes="btn-row"):
                    yield Button("Generate", id="codename-gen", variant="primary")

            with TabPane("7 Strength", id="checker"), VerticalScroll():
                yield Static("Analysed in memory. Never stored, logged, or added to history.",
                             classes="note")
                with Horizontal(classes="opt-row"):
                    yield Input(placeholder="Paste a password to analyse", password=True,
                                id="checker-input")
                    yield Button("Show", id="checker-toggle", classes="small")
                    yield Button("Clear", id="checker-clear", classes="small")
                with Vertical(id="checker-strength", classes="strength"):
                    yield Label("", id="checker-strength-label")
                    yield ProgressBar(total=BAR_TOTAL, show_eta=False, show_percentage=False,
                                      id="checker-bar")
                yield Static("", id="checker-composition")
                yield DataTable(id="checker-crack", cursor_type="none", zebra_stripes=True)
                yield Static("", id="checker-warnings")

        with Vertical(id="history"):
            with Horizontal(id="history-head"):
                yield Label("Recent output · memory only · Enter to copy", id="history-title")
                yield Button("Clear", id="history-clear", compact=True)
            yield DataTable(id="history-table", cursor_type="row", zebra_stripes=True)
        yield Footer()

    def on_mount(self) -> None:
        # Compact = 1 row instead of 3; without it the taller tabs need scrollbars. Generate/Copy
        # stay full-size (trimmed to 2 rows in CSS) so the primary actions stand out.
        for w in self.query("Button, Select, Input, Checkbox"):
            if not (w.parent and w.parent.has_class("btn-row")):
                w.compact = True
        self.query_one("#history-table", DataTable).add_columns("Type", "Value")
        self.query_one("#codename-table", DataTable).add_columns(
            *(cn.KIND_LABELS[k] for k in cn.KINDS)
        )
        self.query_one("#checker-crack", DataTable).add_columns(
            "Scenario", "Assumes", "Expected time"
        )
        for w in self.query(".strength"):
            w.display = False
        self.query_one("#checker-crack").display = False
        self._render_combo_parts()
        self._render_history()

    # ─── Generation ───────────────────────────────────────────────────────────

    def _active_tab(self) -> str:
        return self.query_one(TabbedContent).active

    def _checked(self, widget_id: str) -> bool:
        return self.query_one(f"#{widget_id}", Checkbox).value

    def _select(self, widget_id: str) -> object:
        return self.query_one(f"#{widget_id}", Select).value

    def _generate(self, key: str) -> None:
        if key == "codename":
            self.codenames = cn.generate_all()
            self._render_codenames()
            return
        if key == "phrase":
            res = g.simple_phrase(
                self._checked("phrase-cap"), self._checked("phrase-num"),
                self._checked("phrase-sym"),
            )
        elif key == "random":
            length_input = self.query_one("#random-length", Input)
            validation = length_input.validate(length_input.value)
            if validation is not None and not validation.is_valid:
                self.notify("Length must be a whole number from 8 to 64.", severity="error")
                return
            if not any(self._checked(f"random-{c}")
                       for c in ("upper", "lower", "digits", "symbols")):
                self.notify("Select at least one character set.", severity="error")
                return
            res = g.true_random(
                self._checked("random-upper"), self._checked("random-lower"),
                self._checked("random-digits"), self._checked("random-symbols"),
                int(length_input.value),
            )
        elif key == "diceware":
            res = g.diceware(int(self._select("diceware-count")),  # type: ignore[arg-type]
                             str(self._select("diceware-sep")))
        elif key == "combo":
            if not self.combo_parts:
                self.notify("Add at least one part first.", severity="warning")
                return
            res = g.combination(
                list(self.combo_parts), self.query_one("#combo-sep", Input).value,
                self._checked("combo-cap"),
            )
        elif key == "key":
            res = g.encryption_key(int(self._select("key-bits")),  # type: ignore[arg-type]
                                   str(self._select("key-format")))
        else:
            return

        self.results[key] = res.value
        # Text, not markup: symbols like "[" would otherwise be parsed as Rich markup.
        self.query_one(f"#{key}-result", Static).update(Text(res.value))
        self.query_one(f"#{key}-copy", Button).disabled = False
        self._render_strength(key, res.entropy)
        self._add_history(TAB_LABELS[key], res.value)

    def _render_strength(self, key: str, entropy: float) -> None:
        label, cls = g.strength_info(entropy)
        box = self.query_one(f"#{key}-strength", Vertical)
        box.display = True
        box.set_classes(f"strength s-{cls}")
        self.query_one(f"#{key}-strength-label", Label).update(
            Text(f"{label} · {round(entropy)} bits")
        )
        self.query_one(f"#{key}-bar", ProgressBar).update(
            progress=max(2.0, min(float(BAR_TOTAL), entropy))
        )

    # ─── Clipboard ────────────────────────────────────────────────────────────

    def _copy(self, text: str) -> None:
        # No auto-clear, deliberately: wiping a clipboard the user has since refilled does more
        # harm than the residual risk it removes.
        try:
            pyperclip.copy(text)
            self.notify("Copied to clipboard.")
        except pyperclip.PyperclipException:
            # No native clipboard (headless Linux, SSH). OSC 52 asks the terminal to do it;
            # we can't confirm the terminal honoured it.
            self.copy_to_clipboard(text)
            self.notify("Sent to terminal clipboard (OSC 52).")

    # ─── History ──────────────────────────────────────────────────────────────

    def _add_history(self, kind: str, value: str) -> None:
        self.history.insert(0, (kind, value))
        del self.history[MAX_HISTORY:]
        self._render_history()

    def _render_history(self) -> None:
        table = self.query_one("#history-table", DataTable)
        table.clear()
        for i, (kind, value) in enumerate(self.history):
            table.add_row(Text(kind), Text(value), key=str(i))

    # ─── Combination parts ────────────────────────────────────────────────────

    def _render_combo_parts(self) -> None:
        host = self.query_one("#combo-parts", Horizontal)
        host.remove_children()
        if not self.combo_parts:
            host.mount(Static("Add parts above to build a structure.", classes="note"))
            return
        host.mount_all(
            Button(f"{part} ×", name=str(i), classes="small combo-chip", compact=True)
            for i, part in enumerate(self.combo_parts)
        )

    # ─── Code names ───────────────────────────────────────────────────────────

    def _render_codenames(self) -> None:
        table = self.query_one("#codename-table", DataTable)
        table.clear()
        if not self.codenames:
            return
        case = str(self._select("codename-case"))
        # One column per kind, so each row holds one name of every kind.
        for row in zip(*(self.codenames[k] for k in cn.KINDS)):
            table.add_row(*(Text(cn.format_name(n, k, case)) for n, k in zip(row, cn.KINDS)))
        table.focus()

    def _copy_codename(self) -> None:
        table = self.query_one("#codename-table", DataTable)
        if not self.codenames:
            self.notify("Nothing generated yet.", severity="warning")
            return
        value = str(table.get_cell_at(table.cursor_coordinate))
        self._copy(value)
        self._add_history(TAB_LABELS["codename"], value)

    # ─── Strength checker ─────────────────────────────────────────────────────

    def _render_checker(self, pwd: str) -> None:
        analysis = g.analyze_password(pwd)
        box = self.query_one("#checker-strength", Vertical)
        crack = self.query_one("#checker-crack", DataTable)
        comp_w = self.query_one("#checker-composition", Static)
        warn_w = self.query_one("#checker-warnings", Static)
        crack.clear()
        if analysis is None:
            box.display = False
            crack.display = False
            comp_w.update("")
            warn_w.update("")
            return

        self._render_strength("checker", analysis.entropy)

        c = analysis.composition
        comp = Text("COMPOSITION  ", style="bold")
        for name, flag in (("lower", "lower"), ("UPPER", "upper"), ("digits", "digit"),
                           ("symbols", "symbol"), ("space", "space"), ("extended", "extended")):
            comp.append(f"[{name}] ", style="green" if c[flag] else "dim")
        comp.append(f" pool {c['pool']} · {c['length']} characters", style="dim")
        comp_w.update(comp)

        crack.display = True
        for ct in analysis.crack_times:
            crack.add_row(
                Text(ct.scenario.label), Text(ct.scenario.context, style="dim"),
                Text(ct.text, style=TIER_STYLES[ct.tier], justify="right"),
            )

        if analysis.warnings:
            warn = Text("OBSERVATIONS\n", style="bold")
            for w in analysis.warnings:
                warn.append(f"• {w.text}\n", style=LEVEL_STYLES[w.level])
            warn_w.update(warn)
        else:
            warn_w.update("")

    # ─── Events ───────────────────────────────────────────────────────────────

    @on(Button.Pressed)
    def _button(self, event: Button.Pressed) -> None:
        btn = event.button
        bid = btn.id or ""
        if btn.has_class("combo-chip") and btn.name is not None:
            del self.combo_parts[int(btn.name)]
            self._render_combo_parts()
        elif bid.endswith("-gen"):
            self._generate(bid.removesuffix("-gen"))
        elif bid.endswith("-copy"):
            self._copy_tab(bid.removesuffix("-copy"))
        elif bid.startswith("add-"):
            self.combo_parts.append(bid.removeprefix("add-"))
            self._render_combo_parts()
        elif bid == "combo-clear":
            self.combo_parts.clear()
            self._render_combo_parts()
        elif bid == "history-clear":
            self.action_clear_history()
        elif bid == "checker-toggle":
            inp = self.query_one("#checker-input", Input)
            inp.password = not inp.password
            btn.label = "Show" if inp.password else "Hide"
        elif bid == "checker-clear":
            self.query_one("#checker-input", Input).value = ""

    @on(Select.Changed, "#codename-case")
    def _codename_case_changed(self) -> None:
        self._render_codenames()

    @on(DataTable.CellSelected, "#codename-table")
    def _codename_selected(self) -> None:
        self._copy_codename()

    @on(Input.Changed, "#checker-input")
    def _checker_changed(self, event: Input.Changed) -> None:
        self._render_checker(event.value)

    @on(DataTable.RowSelected, "#history-table")
    def _history_selected(self, event: DataTable.RowSelected) -> None:
        idx = int(event.row_key.value or 0)
        if idx < len(self.history):
            self._copy(self.history[idx][1])

    def _copy_tab(self, key: str) -> None:
        value = self.results.get(key)
        if value is None:
            self.notify("Nothing generated yet.", severity="warning")
            return
        self._copy(value)

    # ─── Actions ──────────────────────────────────────────────────────────────

    def action_generate(self) -> None:
        self._generate(self._active_tab())

    def action_copy(self) -> None:
        tab = self._active_tab()
        if tab == "codename":
            self._copy_codename()
        elif tab != "checker":
            self._copy_tab(tab)

    def action_clear_history(self) -> None:
        self.history.clear()
        self._render_history()
        self.notify("History cleared.")

    def action_cycle_history(self) -> None:
        i = HISTORY_SIZES.index(self._history_size)
        self._set_history_size(HISTORY_SIZES[(i + 1) % len(HISTORY_SIZES)])

    def _set_history_size(self, size: str) -> None:
        self._history_size = size
        for s in HISTORY_SIZES:
            self.screen.set_class(s == size, f"history-{s}")
        if size == "full":
            self.query_one("#history-table", DataTable).focus()

    def action_show_tab(self, tab: str) -> None:
        # Tabs are hidden while history is full screen; picking one should bring them back.
        if self._history_size == "full":
            self._set_history_size("normal")
        self.query_one(TabbedContent).active = tab

