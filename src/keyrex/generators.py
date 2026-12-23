"""Pure password generation and analysis functions.

Port of generators.js from the Keyrex web app. No UI imports here so the logic can be tested
on its own.
"""

from __future__ import annotations

import base64
import math
import re
import secrets
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files

SYMBOLS = "!@#$%^&*()-_=+[]{}|;:,.<>?"
DIGITS = "0123456789"
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWER = "abcdefghijklmnopqrstuvwxyz"

ADJECTIVES = (
    "able active agile amber ancient angry azure bold brave bright "
    "bronze calm cheerful chilly clever cloudy cobalt cold cool cosmic "
    "cozy crisp curious damp dark daring dazzling deep dense dusty "
    "eager early electric emerald endless epic fancy fast fierce fiery "
    "fluffy frosty fuzzy gentle giant golden great happy hollow humble "
    "icy jagged jolly jumpy keen kinetic large lazy lively lone "
    "loud lovely loyal lucky lunar magical massive mellow mighty misty "
    "moody mossy muddy murky mystic narrow noble noisy neon nimble "
    "odd orange ornate pale patient peaceful peppy petite pink plain "
    "plump polar pretty proud quick quiet radiant rapid rare reckless "
    "red regal rigid rocky rosy round royal rusty sandy savage "
    "scarlet shiny shy silent silver sleek slim slow small smart "
    "smoky smooth snappy sneaky solar solid speedy spicy stark steep "
    "stern stiff still stony stormy strange sturdy sunny super swift "
    "tall tangy tidy tiny tough turbulent twisty unique vast vibrant "
    "vivid warm wavy wiggly wild windy wise witty woolly yellow "
    "young zesty zippy"
).split()

NOUNS = (
    "anchor ant anvil apple arrow axe badge banana barrel beacon "
    "bear beetle bell berry bird blade blaze bloom bolt boulder "
    "brook buck buffalo button cabin cactus camel canyon castle cave "
    "cedar chain cherry chisel cloud clover cobra comet compass condor "
    "coral cougar crane crater creek crystal dagger dawn deer delta "
    "dew diamond dingo dome dune dust eagle echo ember falcon "
    "fern finch fjord flint flower fog forest forge fossil frost "
    "gale garnet gate gecko geyser glacier glyph grove hammer harbor "
    "hawk hazel heron hill hollow horn hound hyena ibex island "
    "ivory jaguar jasper jay kelp kite knoll lark lava leaf "
    "ledge lemur lightning lion lotus lynx maple marsh meadow mesa "
    "meteor mint mist moose moth mountain mud mule nebula needle "
    "nook oak opal orbit otter owl peak pebble petal pine "
    "pixel pond pony porcupine prairie pulse python quail quartz rabbit "
    "raven reef ridge ripple river robin rock rook ruby sable "
    "sage salmon sand sapling sapphire seal shadow shark shore shrew "
    "sierra signal slate sloth snake spark sphinx spider spike spring "
    "spruce squirrel star stag stone storm stream summit sun swamp "
    "swift sword talon thorn thunder tide tiger timber toad torch "
    "tower trail tundra turtle tusk vale valley vapor viper vole "
    "vulture weasel web wedge whale willow wolf wren yak yew zebra"
).split()

VERBS = (
    "bend bite blast blaze blend blink bloom blow bolt bounce "
    "brake break brew burn burst carve catch charge chase chop "
    "churn clash claw climb coil crack craft crash crawl crush "
    "cut dash dig dive dodge drag draw drift drill drive "
    "drop echo escape fall fetch fire flash flip float flow "
    "fly fold freeze glow grab grind grip grow guard guide "
    "hammer hide hook hunt hurl ignite jump kick kneel land "
    "launch leap lift lock loop lunge melt merge morph move "
    "nudge orbit pace pierce pivot plunge press pull pulse push "
    "reach roll roar rotate rush sail scale scan scatter seize "
    "shake shape shatter shift shoot shrink sink skip slide smash "
    "snap soar spark spin splash split spring sprint stab stamp "
    "stand strike surge sweep swing swipe track twist vault veer "
    "warp whirl wrap zoom"
).split()

# The count is load-bearing: Diceware entropy is log2(len(list)), so a truncated list would
# silently overstate every passphrase.
EFF_WORDLIST_SIZE = 7776

COMBO_PARTS = ("noun", "verb", "adjective", "number", "symbol", "letters")


@dataclass(frozen=True)
class GenResult:
    """A generated secret and its entropy in bits."""

    value: str
    entropy: float


@cache
def load_eff_wordlist() -> tuple[str, ...]:
    """Load the bundled EFF Large Wordlist.

    Returns:
        The 7776 words, in list order.

    Raises:
        RuntimeError: If the bundled list is not exactly 7776 words.
    """
    text = files("keyrex").joinpath("data/eff_large_wordlist.txt").read_text(encoding="utf-8")
    words = tuple(w for w in text.split() if w)
    if len(words) != EFF_WORDLIST_SIZE:
        raise RuntimeError(f"EFF wordlist has {len(words)} words, expected {EFF_WORDLIST_SIZE}")
    return words


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def simple_phrase(capitalize: bool, include_number: bool, include_symbol: bool) -> GenResult:
    """Generate an adjective+noun phrase with optional number and symbol suffixes.

    Args:
        capitalize: Capitalize the first letter of each word.
        include_number: Append a number 0-99.
        include_symbol: Append one symbol.

    Returns:
        The phrase and its entropy.
    """
    adj = secrets.choice(ADJECTIVES)
    noun = secrets.choice(NOUNS)
    if capitalize:
        adj, noun = _cap(adj), _cap(noun)
    value = adj + noun
    if include_number:
        value += str(secrets.randbelow(100))
    if include_symbol:
        value += secrets.choice(SYMBOLS)

    pool = len(ADJECTIVES) * len(NOUNS)
    if include_number:
        pool *= 100
    if include_symbol:
        pool *= len(SYMBOLS)
    return GenResult(value, math.log2(pool))


def true_random(
    use_upper: bool, use_lower: bool, use_digits: bool, use_symbols: bool, length: int
) -> GenResult:
    """Generate uniformly random characters from the selected character classes.

    Args:
        use_upper: Include A-Z.
        use_lower: Include a-z.
        use_digits: Include 0-9.
        use_symbols: Include SYMBOLS.
        length: Number of characters.

    Returns:
        The string and its entropy.

    Raises:
        ValueError: If no character class is selected.
    """
    charset = ""
    if use_upper:
        charset += UPPER
    if use_lower:
        charset += LOWER
    if use_digits:
        charset += DIGITS
    if use_symbols:
        charset += SYMBOLS
    if not charset:
        # No silent fallback: the caller would get a password that ignores its settings.
        raise ValueError("select at least one character class")

    value = "".join(secrets.choice(charset) for _ in range(length))
    return GenResult(value, math.log2(len(charset)) * length)


def diceware(word_count: int, separator: str) -> GenResult:
    """Generate a passphrase from the EFF Large Wordlist.

    Args:
        word_count: Number of words.
        separator: String placed between words.

    Returns:
        The passphrase and its entropy.
    """
    words = load_eff_wordlist()
    picked = [secrets.choice(words) for _ in range(word_count)]
    return GenResult(separator.join(picked), math.log2(len(words)) * word_count)


def combination(parts: list[str], separator: str, capitalize: bool) -> GenResult:
    """Build a secret from an ordered list of part types.

    Args:
        parts: Part names from COMBO_PARTS.
        separator: String placed between segments.
        capitalize: Capitalize word and letter segments.

    Returns:
        The joined value and the summed entropy of its parts.

    Raises:
        ValueError: If a part name is not in COMBO_PARTS.
    """
    entropy = 0.0
    segments: list[str] = []
    word_lists = {"noun": NOUNS, "verb": VERBS, "adjective": ADJECTIVES}
    for part in parts:
        if part in word_lists:
            pool = word_lists[part]
            entropy += math.log2(len(pool))
            w = secrets.choice(pool)
            segments.append(_cap(w) if capitalize else w)
        elif part == "number":
            entropy += math.log2(100)
            segments.append(str(secrets.randbelow(100)))
        elif part == "symbol":
            entropy += math.log2(len(SYMBOLS))
            segments.append(secrets.choice(SYMBOLS))
        elif part == "letters":
            n = 3
            entropy += math.log2(26) * n
            letters = "".join(secrets.choice(LOWER) for _ in range(n))
            segments.append(_cap(letters) if capitalize else letters)
        else:
            raise ValueError(f"unknown part {part!r}; expected one of {', '.join(COMBO_PARTS)}")
    return GenResult(separator.join(segments), entropy)


def encryption_key(bits: int, fmt: str) -> GenResult:
    """Generate raw key material.

    Args:
        bits: Key size in bits; must be a multiple of 8.
        fmt: "hex" or "base64".

    Returns:
        The encoded key and its entropy (equal to bits).
    """
    raw = secrets.token_bytes(bits // 8)
    value = raw.hex() if fmt == "hex" else base64.b64encode(raw).decode("ascii")
    return GenResult(value, float(bits))


# ─── Strength meter ──────────────────────────────────────────────────────────


def strength_info(entropy: float) -> tuple[str, str]:
    """Map entropy to a label and a severity class ("bad", "mid", "good")."""
    if entropy < 45:
        return "Weak", "bad"
    if entropy < 60:
        return "Fair", "mid"
    if entropy < 80:
        return "Good", "mid"
    if entropy < 110:
        return "Strong", "good"
    return "Very strong", "good"


# ─── Password Strength Analyzer ──────────────────────────────────────────────


@dataclass(frozen=True)
class CrackScenario:
    key: str
    label: str
    rate: float
    context: str


CRACK_SCENARIOS = (
    CrackScenario("online", "Online attack", 1e2, "Web login with rate limiting"),
    CrackScenario("leaked", "Leaked hash (bcrypt)", 1e4, "Properly hashed database breach"),
    CrackScenario("offline", "Fast offline (MD5)", 1e9, "Stolen hash, consumer GPU"),
    CrackScenario("gpu", "GPU cluster", 1e12, "100-GPU dedicated cracking rig"),
    CrackScenario("nation", "Nation-state", 1e15, "Intelligence agency–level capability"),
)

KEYBOARD_PATTERNS = (
    "qwerty qwert asdfg asdf zxcvb zxcv 12345 123456 11111 00000 password passw0rd "
    "letmein welcome monkey dragon master shadow sunshine"
).split()

# Anything in KEYBOARD_PATTERNS is among the first handful of guesses any real cracker makes,
# so the matched span is worth ~6 bits (top ~64), not log2(pool) * length. Without this,
# "password123" scores 57 bits and reads as safe for millions of years.
KNOWN_PATTERN_BITS = 6

_SEQUENTIAL_RE = re.compile(
    "abc|bcd|cde|def|efg|fgh|ghi|hij|ijk|jkl|klm|lmn|mno|nop|opq|pqr|qrs|rst|stu|tuv|uvw|vwx"
    "|wxy|xyz|012|123|234|345|456|567|678|789",
    re.IGNORECASE,
)
_SYMBOL_RE = re.compile(r"[!-/:-@\[-`{-~]")


def dictionary_penalty(pwd: str, raw_entropy: float, pool_bits: float) -> tuple[float, str | None]:
    """Cap entropy when the password contains a known pattern.

    Returns:
        (entropy, longest matched pattern or None).
    """
    lc = pwd.lower()
    longest: str | None = None
    for p in KEYBOARD_PATTERNS:
        if p in lc and (longest is None or len(p) > len(longest)):
            longest = p
    if longest is None:
        return raw_entropy, None
    remaining = max(0, len(pwd) - len(longest))
    return min(raw_entropy, KNOWN_PATTERN_BITS + pool_bits * remaining), longest


def log2_choose(n: int, k: int) -> float:
    """log2 of C(n, k), summed in log space so it stays finite."""
    return sum(math.log2((n - i) / (i + 1)) for i in range(k))


def repetition_penalty(pwd: str, raw_entropy: float, pool: int) -> float:
    """Cap entropy for passwords built from few distinct characters.

    Charset entropy assumes independent draws. With repeats the real search space is "pick
    which u symbols appear, then arrange them". Without this, "aaaaaaaaaa" scores 47 bits.
    """
    unique = len(set(pwd))
    # The pool is only an estimate for non-ASCII text (a flat 64), so `unique` can exceed it. The
    # model then gives no tighter bound, and log2_choose() would take the log of zero.
    if unique >= len(pwd) or unique > pool:
        return raw_entropy
    return min(raw_entropy, log2_choose(pool, unique) + len(pwd) * math.log2(unique))


# zxcvbn refuses longer input, and its run time grows fast with length.
ZXCVBN_MAX_LENGTH = 72

# A zxcvbn match shorter than this is treated as random characters. Random strings contain
# two- and three-character dictionary hits by accident ("at", "he"), and counting those as
# patterns would mark generated passwords down.
MIN_PATTERN_LENGTH = 4

# Patterns count only if together they cover at least this share of the password. Long random
# strings hold short dates and repeats by accident: three in four 256-bit hex keys contain a
# digit run that zxcvbn reads as a date. Below this share the unmatched rest carries the
# strength anyway.
MIN_PATTERN_COVERAGE = 1 / 3

_DICTIONARY_KINDS = {
    "passwords": "common password",
    "male_names": "name",
    "female_names": "name",
    "surnames": "name",
}
_PATTERN_KINDS = {
    "spatial": "keyboard walk",
    "repeat": "repeated block",
    "sequence": "sequence",
    "regex": "year",
    "date": "date",
}


def pattern_entropy(pwd: str, pool_bits: float) -> tuple[float, list[str]]:
    """Estimate entropy from the guessable patterns zxcvbn finds.

    zxcvbn splits the password into words, names, dates, keyboard walks and unmatched runs. A
    pattern counts for the guesses zxcvbn gives it. An unmatched run counts as random
    characters from the detected pool, not zxcvbn's flat 10 per character, so a generated
    password scores the same here as in the generator that made it.

    Args:
        pwd: The password to analyse.
        pool_bits: Bits per character of the detected character pool.

    Returns:
        (entropy, kinds of pattern found, in order, without repeats). Never the matched text:
        the checker input may be hidden on screen.
    """
    # Imported here so generator-only runs don't load zxcvbn's word lists.
    from zxcvbn import zxcvbn

    head, tail = pwd[:ZXCVBN_MAX_LENGTH], pwd[ZXCVBN_MAX_LENGTH:]
    sequence = zxcvbn(head)["sequence"]

    def is_pattern(m: dict) -> bool:
        return m["pattern"] != "bruteforce" and len(m["token"]) >= MIN_PATTERN_LENGTH

    covered = sum(len(m["token"]) for m in sequence if is_pattern(m))
    if covered < len(pwd) * MIN_PATTERN_COVERAGE:
        return pool_bits * len(pwd), []

    entropy = pool_bits * len(tail)
    kinds: list[str] = []
    for m in sequence:
        token = m["token"]
        if not is_pattern(m):
            entropy += pool_bits * len(token)
            continue
        entropy += min(pool_bits * len(token), float(m["guesses_log10"]) * math.log2(10))
        if m["pattern"] == "dictionary":
            kind = _DICTIONARY_KINDS.get(m.get("dictionary_name", ""), "common word")
        else:
            kind = _PATTERN_KINDS.get(m["pattern"], m["pattern"])
        if kind not in kinds:
            kinds.append(kind)
    return entropy, kinds


def format_crack_time(seconds: float) -> tuple[str, int]:
    """Render a duration as human text plus a tier 0 (instant) to 5 (effectively never)."""
    if not math.isfinite(seconds) or seconds > 1e30:
        return "Heat death of the universe", 5
    if seconds < 1:
        return "Instant", 0
    if seconds < 60:
        return f"{round(seconds)} sec", 0 if seconds < 10 else 1
    if seconds < 3600:
        return f"{round(seconds / 60)} min", 1
    if seconds < 86400:
        return f"{round(seconds / 3600)} hr", 1

    days = seconds / 86400
    years = days / 365.25
    if days < 30:
        return f"{round(days)} day{'s' if days >= 2 else ''}", 2
    if days < 365:
        return f"{round(days / 30)} month{'s' if days >= 60 else ''}", 2
    if years < 10:
        return f"{years:.1f} year{'s' if years >= 2 else ''}", 3
    if years < 1e3:
        return f"{round(years):,} years", 3
    if years < 1e6:
        return f"{years / 1e3:.1f}K years", 4
    if years < 1e9:
        return f"{years / 1e6:.1f} million years", 4
    if years < 1e12:
        return f"{years / 1e9:.1f} billion years", 5
    return f"{years / 1e12:.1f} trillion years", 5


@dataclass(frozen=True)
class CrackTime:
    scenario: CrackScenario
    seconds: float
    text: str
    tier: int


@dataclass(frozen=True)
class Observation:
    level: str  # "bad", "warn" or "info"
    text: str


@dataclass(frozen=True)
class Analysis:
    entropy: float
    raw_entropy: float
    dictionary_hit: str | None
    patterns: list[str]
    crack_times: list[CrackTime]
    warnings: list[Observation]
    composition: dict[str, int | bool] = field(default_factory=dict)


def analyze_password(pwd: str) -> Analysis | None:
    """Estimate the strength of a password.

    Args:
        pwd: The password to analyse.

    Returns:
        The analysis, or None for an empty string.
    """
    if not pwd:
        return None
    length = len(pwd)

    has_lower = bool(re.search(r"[a-z]", pwd))
    has_upper = bool(re.search(r"[A-Z]", pwd))
    has_digit = bool(re.search(r"[0-9]", pwd))
    has_symbol = bool(_SYMBOL_RE.search(pwd))
    has_space = " " in pwd
    has_extended = any(ord(c) > 0x7F for c in pwd)

    pool = 0
    if has_lower:
        pool += 26
    if has_upper:
        pool += 26
    if has_digit:
        pool += 10
    if has_symbol:
        pool += 32
    if has_space:
        pool += 1
    if has_extended:
        pool += 64
    if pool == 0:
        pool = 26

    pool_bits = math.log2(pool)
    raw_entropy = pool_bits * length

    # Charset entropy is an upper bound. Take the weakest model that applies; an attacker only
    # needs the cheapest route.
    dict_entropy, hit = dictionary_penalty(pwd, raw_entropy, pool_bits)
    pattern_bits, patterns = pattern_entropy(pwd, pool_bits)
    entropy = max(0.0, min(
        dict_entropy, repetition_penalty(pwd, raw_entropy, pool), pattern_bits
    ))

    # Expected time = half the search space. Cap the exponent so 2**x doesn't overflow a float.
    exp = max(0.0, entropy - 1)
    half_space = math.inf if exp > 1000 else 2.0**exp
    crack_times = []
    for s in CRACK_SCENARIOS:
        secs = half_space / s.rate
        text, tier = format_crack_time(secs)
        crack_times.append(CrackTime(s, secs, text, tier))

    warnings: list[Observation] = []
    if length < 8:
        warnings.append(Observation("bad", "Too short — 12 characters is the practical floor"))
    elif length < 12:
        warnings.append(Observation("warn", "Moderate length — 16+ for anything that matters"))

    if re.fullmatch(r"(.)\1+", pwd):
        warnings.append(Observation("bad", "Every character is the same"))
    if re.fullmatch(r"[0-9]+", pwd):
        warnings.append(Observation("bad", "Digits only — falls instantly"))
    if re.fullmatch(r"[a-zA-Z]+", pwd):
        warnings.append(Observation("warn", "Letters only — add digits or symbols"))
    if re.fullmatch(r"[a-z]+", pwd):
        warnings.append(Observation("warn", "All lowercase — no case variation to search"))

    if hit:
        warnings.append(Observation(
            "bad",
            f'Contains "{hit}", which sits in every cracking wordlist — a dictionary attack '
            "finds this immediately, whatever the times above say",
        ))
    elif patterns:
        # A long passphrase is also "built from words". Report it, but not as a fault.
        level = "bad" if entropy < 60 else "warn" if entropy < 80 else "info"
        warnings.append(Observation(
            level,
            f"Built from guessable parts ({', '.join(patterns)}) — crackers try these "
            "before random characters",
        ))
    if _SEQUENTIAL_RE.search(pwd):
        warnings.append(Observation("warn", "Contains a run of sequential characters (abc, 123…)"))
    if length > 3 and pwd == pwd[::-1]:
        warnings.append(Observation("info", "This is a palindrome"))

    uniq = len(set(pwd))
    if length >= 8 and uniq / length < 0.4:
        plural = "" if uniq == 1 else "s"
        warnings.append(Observation(
            "warn", f"Low variety — {uniq} unique character{plural} across {length}"
        ))

    composition: dict[str, int | bool] = {
        "lower": has_lower, "upper": has_upper, "digit": has_digit, "symbol": has_symbol,
        "space": has_space, "extended": has_extended, "pool": pool, "length": length,
    }
    return Analysis(entropy, raw_entropy, hit, patterns, crack_times, warnings, composition)
