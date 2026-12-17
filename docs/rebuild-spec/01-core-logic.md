# Core logic

Part 1 and part 2 go in `src/keyrex/generators.py`. Part 3 goes in `src/keyrex/codenames.py`.

## Part 1: generators

### Constants

```python
SYMBOLS = "!@#$%^&*()-_=+[]{}|;:,.<>?"      # 26 characters, this order
DIGITS = "0123456789"
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWER = "abcdefghijklmnopqrstuvwxyz"
EFF_WORDLIST_SIZE = 7776
COMBO_PARTS = ("noun", "verb", "adjective", "number", "symbol", "letters")
```

`ADJECTIVES` (163 words), `NOUNS` (211) and `VERBS` (134) come from `assets/builtin_words.py`.
They are lists; keep the order.

### Result type

`GenResult(value: str, entropy: float)`, a frozen dataclass. Entropy is in bits and is never
rounded here.

### Functions

`_cap(s)` below means: first character uppercase, the rest unchanged.

| Function | Draw order and result | Entropy |
|---|---|---|
| `load_eff_wordlist() -> tuple[str, ...]` | Reads `data/eff_large_wordlist.txt`, split on whitespace. Cached. Raises `RuntimeError` if there are not exactly 7776 words, because a short list would silently overstate entropy. | |
| `simple_phrase(capitalize, include_number, include_symbol)` | `choice(ADJECTIVES)`, `choice(NOUNS)`, then if on `randbelow(100)`, then if on `choice(SYMBOLS)`. All joined with no separator. Numbers are not zero-padded. `capitalize` applies `_cap` to both words. | log2(163 × 211 × 100 if number × 26 if symbol) |
| `true_random(use_upper, use_lower, use_digits, use_symbols, length)` | Charset is UPPER + LOWER + DIGITS + SYMBOLS, only the selected ones, in that order. If none is selected, LOWER. Then `choice(charset)` once per character. It does not guarantee a character from each class. | log2(len(charset)) × length |
| `diceware(word_count, separator)` | `choice(words)` per word, joined with the separator. Words can repeat. | log2(7776) × word_count |
| `combination(parts, separator, capitalize)` | One segment per part, in order, joined with the separator. Parts can repeat. See the next table. | Sum of the parts |
| `encryption_key(bits, fmt)` | `token_bytes(bits // 8)`. `"hex"` gives lowercase hex; any other value gives standard Base64 with padding. | `float(bits)` |

Segments for `combination`:

| Part | Draw | Capitalize applies | Entropy |
|---|---|---|---|
| `noun`, `verb`, `adjective` | `choice(list)` | yes | log2(list size) |
| `number` | `str(randbelow(100))` | no | log2(100) |
| `symbol` | `choice(SYMBOLS)` | no | log2(26) |
| `letters` | `choice(LOWER)` three times | yes (first letter) | 3 × log2(26) |
| anything else | empty string, no draw | | 0 |

### Strength label

`strength_info(entropy) -> (label, severity)`

| Entropy | Label | Severity |
|---|---|---|
| < 45 | Weak | `bad` |
| < 60 | Fair | `mid` |
| < 80 | Good | `mid` |
| < 110 | Strong | `good` |
| 110 or more | Very strong | `good` |

## Part 2: password strength analyzer

`analyze_password(pwd) -> Analysis | None`. Returns `None` for an empty string.

### Types (frozen dataclasses)

```python
CrackScenario(key: str, label: str, rate: float, context: str)
CrackTime(scenario: CrackScenario, seconds: float, text: str, tier: int)
Observation(level: str, text: str)          # level is "bad", "warn" or "info"
Analysis(entropy: float, raw_entropy: float, dictionary_hit: str | None,
         crack_times: list[CrackTime], warnings: list[Observation],
         composition: dict[str, int | bool])
```

`CRACK_SCENARIOS`, in this order. The last context contains an en dash.

| key | label | rate (guesses/s) | context |
|---|---|---|---|
| `online` | Online attack | 1e2 | Web login with rate limiting |
| `leaked` | Leaked hash (bcrypt) | 1e4 | Properly hashed database breach |
| `offline` | Fast offline (MD5) | 1e9 | Stolen hash, consumer GPU |
| `gpu` | GPU cluster | 1e12 | 100-GPU dedicated cracking rig |
| `nation` | Nation-state | 1e15 | Intelligence agency–level capability |

### Step 1: character pool

Add up the size of each class present in the password.

| composition key | Present when the password has | Adds |
|---|---|---|
| `lower` | `a-z` | 26 |
| `upper` | `A-Z` | 26 |
| `digit` | `0-9` | 10 |
| `symbol` | ASCII punctuation, regex ``[!-/:-@\[-`{-~]`` | 32 |
| `space` | a space character | 1 |
| `extended` | any code point above 0x7F | 64 |

If the sum is 0 (for example a lone tab), use 26. `composition` holds these six booleans plus
`pool` (the sum) and `length` (`len(pwd)`), in this order.

`pool_bits = log2(pool)` and `raw_entropy = pool_bits * length`.

### Step 2: penalties

`entropy = max(0.0, min(dictionary result, repetition result))`. Both start from `raw_entropy`.

`dictionary_penalty(pwd, raw_entropy, pool_bits) -> (entropy, hit)`

- `KEYBOARD_PATTERNS`, in order: `qwerty qwert asdfg asdf zxcvb zxcv 12345 123456 11111 00000
  password passw0rd letmein welcome monkey dragon master shadow sunshine`
- Find the longest pattern contained in the lowercased password. If two have the same length, the
  first in the list wins.
- No pattern: `(raw_entropy, None)`.
- Otherwise `(min(raw_entropy, 6 + pool_bits * (len(pwd) - len(pattern))), pattern)`. The 6 is
  `KNOWN_PATTERN_BITS`: a common pattern is in the first 64 or so guesses.

`repetition_penalty(pwd, raw_entropy, pool) -> float`

- `unique` is the number of distinct characters. If no character repeats, or if `unique` is larger
  than `pool`, return `raw_entropy`. The second case is real: the pool counts all non-ASCII
  characters as 64, and a long text can have more. Without this check `log2_choose` takes the log
  of zero and the UI closes with a traceback.
- Otherwise `min(raw_entropy, log2_choose(pool, unique) + len(pwd) * log2(unique))`.
- `log2_choose(n, k)` is `sum(log2((n - i) / (i + 1)) for i in range(k))`.

### Step 3: crack times

Expected guesses are half the search space: `2.0 ** max(0.0, entropy - 1)`, or infinity if that
exponent is more than 1000. For each scenario, `seconds = guesses / rate`, then
`format_crack_time(seconds) -> (text, tier)`.

Check the rows from the top. `round` is Python's built-in. `days = seconds / 86400`,
`years = days / 365.25`.

| Condition | Text | Tier |
|---|---|---|
| not finite, or seconds > 1e30 | `Heat death of the universe` | 5 |
| seconds < 1 | `Instant` | 0 |
| seconds < 60 | `{round(seconds)} sec` | 0 if seconds < 10, else 1 |
| seconds < 3600 | `{round(seconds/60)} min` | 1 |
| seconds < 86400 | `{round(seconds/3600)} hr` | 1 |
| days < 30 | `{round(days)} day`, plus `s` if days >= 2 | 2 |
| days < 365 | `{round(days/30)} month`, plus `s` if days >= 60 | 2 |
| years < 10 | `{years:.1f} year`, plus `s` if years >= 2 | 3 |
| years < 1e3 | `{round(years):,} years` | 3 |
| years < 1e6 | `{years/1e3:.1f}K years` | 4 |
| years < 1e9 | `{years/1e6:.1f} million years` | 4 |
| years < 1e12 | `{years/1e9:.1f} billion years` | 5 |
| otherwise | `{years/1e12:.1f} trillion years` | 5 |

### Step 4: observations

Add each one that applies, in this order.

| Condition | Level | Text |
|---|---|---|
| length < 8 | bad | `Too short — 12 characters is the practical floor` |
| length 8 to 11 | warn | `Moderate length — 16+ for anything that matters` |
| full match `(.)\1+` | bad | `Every character is the same` |
| full match `[0-9]+` | bad | `Digits only — falls instantly` |
| full match `[a-zA-Z]+` | warn | `Letters only — add digits or symbols` |
| full match `[a-z]+` | warn | `All lowercase — no case variation to search` |
| dictionary hit | bad | `Contains "{hit}", which sits in every cracking wordlist — a dictionary attack finds this immediately, whatever the times above say` |
| has a sequential run | warn | `Contains a run of sequential characters (abc, 123…)` |
| length > 3 and equal to its reverse | info | `This is a palindrome` |
| length >= 8 and unique/length < 0.4 | warn | `Low variety — {unique} unique characters across {length}` (`character` if unique is 1) |

A sequential run is any three ascending neighbours inside `a-z` (ignore case) or `0-9`: `abc`
to `xyz`, `012` to `789`. Descending runs do not count.

## Part 3: code names

Code names are labels, not secrets, so they have no entropy value anywhere in the program.

### Constants and types

```python
KINDS = ("single", "compound", "pair", "operation")
KIND_LABELS = {"single": "Single", "compound": "Compound", "pair": "Two-word",
               "operation": "Operation"}
CASES = ("title", "upper", "lower", "kebab")
MAX_ATTEMPTS = 2000
Name = tuple[str, ...]     # the words of a name, in order
```

`CodenameData`, a frozen dataclass: `adjectives`, `nouns` and `compat` (each
`dict[str, tuple[str, ...]]`, keyed by tag), `blocked_pairs` (frozenset of 2-tuples), `single`,
`prefixes`, `suffixes` (tuples), `blocked_compounds` (frozenset of strings).

### Loading

`parse_data(raw)` turns the parsed TOML into `CodenameData`. Word lists are whitespace-separated
strings. `load_data()` reads the bundled `data/codenames.toml` and calls it; cached.

`parse_data` raises `ValueError` when:

| Problem | Message |
|---|---|
| A word group is empty | `[{section}] {tag} is empty` |
| A word is not ASCII lowercase a-z | `[{section}] {tag}: {word!r} is not lowercase a-z` |
| A word appears twice in a section | `[{section}] {word!r} is in both {first tag} and {tag}` |
| `[compat]` keys are not the same set as `[adjectives]` keys | `[compat] tags {sorted list} do not match [adjectives] tags {sorted list}` |
| `[compat]` names a noun tag that does not exist | `[compat] {adjective tag} names unknown noun tags {sorted list}` |
| A blocked pair does not have two words | `[blocked] pairs must each have two words` |

Duplicates are checked inside `adjectives`, `nouns`, `single`, `prefixes` and `suffixes`
separately. The same word can be a prefix and a suffix. In messages, the last three appear as
section `single` with tag `words`, and section `compound` with tag `prefixes` or `suffixes`.

### Pools

`shares_root(a, b) -> bool`: true if the first `min(4, len(a), len(b))` letters are equal, or if
one word contains the other.

Order matters, because names are drawn by position in the pool. Use file order everywhere.

- `valid_pairs()` (cached, 27269 names). For each adjective tag, build the noun list by joining the
  noun groups in the order `compat` lists them. Then for each adjective in the tag, for each noun:
  keep `(adjective, noun)` unless the pair is blocked or the words share a root.
- `valid_compounds()` (cached, 1531 names). For each prefix, for each suffix: keep
  `(prefix, suffix)` unless they share a root, the last letter of the prefix equals the first
  letter of the suffix, or the joined word is blocked.
- `candidates(kind)`: `single` gives 1-tuples (116 names), `compound` and `pair` give the pools
  above, `operation` gives `("operation", adjective, noun)` for every valid pair. Any other kind
  raises `ValueError` with
  `unknown code name kind {kind!r}; expected one of single, compound, pair, operation`.

### Drawing

`generate(kind, count=4, used=None) -> list[Name]`

1. Draw `secrets.choice(pool)`.
2. If any word of the name is already in `used`, skip it. The fixed word "operation" does not count.
3. Otherwise add its words to `used` and keep the name.
4. Stop when there are `count` names. After `MAX_ATTEMPTS` draws without enough names, raise
   `RuntimeError` with `could only find {n} distinct {kind} names`.

`used` is changed in place, so a caller can share one set between calls. With `None`, start empty.

`generate_all(count=4) -> dict[str, list[Name]]` calls `generate` for each kind in `KINDS` order
with one shared `used` set. No word appears twice in the batch.

### Formatting

`format_name(name, kind, case) -> str`. For `compound`, first join the parts into one word.

| case | `("wandering", "tiger")` as pair | `("storm", "hawk")` as compound |
|---|---|---|
| `title` | `Wandering Tiger` | `Stormhawk` |
| `upper` | `WANDERING TIGER` | `STORMHAWK` |
| `lower` | `wandering tiger` | `stormhawk` |
| `kebab` | `wandering-tiger` | `stormhawk` |

Any other case raises `ValueError` with
`unknown case {case!r}; expected one of title, upper, lower, kebab`.
