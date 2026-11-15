"""Code name generation: tagged word lists with pairing rules.

Code names are labels, not secrets, so there is no entropy figure here. Words and rules live in
data/codenames.toml; this module loads them, checks them, and draws names that follow the rules.
"""

from __future__ import annotations

import secrets
import tomllib
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

KINDS = ("single", "compound", "pair", "operation")
KIND_LABELS = {
    "single": "Single", "compound": "Compound", "pair": "Two-word", "operation": "Operation",
}
CASES = ("title", "upper", "lower", "kebab")

# Gives up rather than loop forever if a batch asks for more distinct names than the lists hold.
MAX_ATTEMPTS = 2000

# A name is its words in order. Compound names are joined with no space when formatted.
Name = tuple[str, ...]


@dataclass(frozen=True)
class CodenameData:
    """Validated word lists and rules from codenames.toml."""

    adjectives: dict[str, tuple[str, ...]]
    nouns: dict[str, tuple[str, ...]]
    compat: dict[str, tuple[str, ...]]
    blocked_pairs: frozenset[tuple[str, str]]
    single: tuple[str, ...]
    prefixes: tuple[str, ...]
    suffixes: tuple[str, ...]
    blocked_compounds: frozenset[str]


def _words(text: str) -> tuple[str, ...]:
    return tuple(text.split())


def _check_words(section: str, groups: dict[str, tuple[str, ...]]) -> None:
    seen: dict[str, str] = {}
    for tag, words in groups.items():
        if not words:
            raise ValueError(f"[{section}] {tag} is empty")
        for w in words:
            if not (w.isascii() and w.isalpha() and w.islower()):
                raise ValueError(f"[{section}] {tag}: {w!r} is not lowercase a-z")
            if w in seen:
                raise ValueError(f"[{section}] {w!r} is in both {seen[w]} and {tag}")
            seen[w] = tag


def parse_data(raw: dict[str, object]) -> CodenameData:
    """Turn parsed TOML into CodenameData and check it.

    Args:
        raw: The result of tomllib.loads() on codenames.toml.

    Returns:
        The validated data.

    Raises:
        ValueError: If a list is empty, has a bad or duplicate word, or a tag is unknown.
    """
    adjectives = {k: _words(v) for k, v in raw["adjectives"].items()}  # type: ignore[attr-defined]
    nouns = {k: _words(v) for k, v in raw["nouns"].items()}  # type: ignore[attr-defined]
    compat = {k: tuple(v) for k, v in raw["compat"].items()}  # type: ignore[attr-defined]
    single = _words(raw["single"]["words"])  # type: ignore[index]
    prefixes = _words(raw["compound"]["prefixes"])  # type: ignore[index]
    suffixes = _words(raw["compound"]["suffixes"])  # type: ignore[index]

    _check_words("adjectives", adjectives)
    _check_words("nouns", nouns)
    _check_words("single", {"words": single})
    _check_words("compound", {"prefixes": prefixes})
    _check_words("compound", {"suffixes": suffixes})

    if set(compat) != set(adjectives):
        raise ValueError(f"[compat] tags {sorted(compat)} do not match [adjectives] tags "
                         f"{sorted(adjectives)}")
    for adj_tag, noun_tags in compat.items():
        unknown = set(noun_tags) - set(nouns)
        if unknown:
            raise ValueError(f"[compat] {adj_tag} names unknown noun tags {sorted(unknown)}")

    blocked = frozenset(tuple(p) for p in raw["blocked"]["pairs"])  # type: ignore[index]
    if any(len(p) != 2 for p in blocked):
        raise ValueError("[blocked] pairs must each have two words")

    return CodenameData(
        adjectives=adjectives,
        nouns=nouns,
        compat=compat,
        blocked_pairs=blocked,  # type: ignore[arg-type]
        single=single,
        prefixes=prefixes,
        suffixes=suffixes,
        blocked_compounds=frozenset(raw["compound"]["blocked"]),  # type: ignore[index]
    )


@cache
def load_data() -> CodenameData:
    """Load and check the bundled codenames.toml.

    Returns:
        The validated data.
    """
    text = files("keyrex").joinpath("data/codenames.toml").read_text(encoding="utf-8")
    return parse_data(tomllib.loads(text))


def shares_root(a: str, b: str) -> bool:
    """Return True if two words look like forms of the same word.

    Catches "storm"/"stormy", "hunting"/"hunter", "hawk"/"nighthawk". It also blocks a few
    unrelated pairs ("sea"/"seal"), which only costs a pair or two.
    """
    n = min(4, len(a), len(b))
    return a[:n] == b[:n] or a in b or b in a


@cache
def valid_pairs() -> tuple[Name, ...]:
    """Every adjective + noun pair that passes the tag, root and block rules.

    Returns:
        The pairs, in list order.
    """
    data = load_data()
    pairs: list[Name] = []
    for adj_tag, adjs in data.adjectives.items():
        nouns = [n for t in data.compat[adj_tag] for n in data.nouns[t]]
        for adj in adjs:
            for noun in nouns:
                if (adj, noun) in data.blocked_pairs or shares_root(adj, noun):
                    continue
                pairs.append((adj, noun))
    return tuple(pairs)


@cache
def valid_compounds() -> tuple[Name, ...]:
    """Every prefix + suffix join that passes the rules.

    A join is skipped if the parts share a root, if it is in the block list, or if the same letter
    meets at the join ("steelleaf"), which is hard to read.

    Returns:
        The (prefix, suffix) pairs, in list order.
    """
    data = load_data()
    return tuple(
        (p, s)
        for p in data.prefixes
        for s in data.suffixes
        if not shares_root(p, s) and p[-1] != s[0] and p + s not in data.blocked_compounds
    )


def candidates(kind: str) -> tuple[Name, ...]:
    """The full pool of names for a kind.

    Args:
        kind: One of KINDS.

    Returns:
        Every name the kind can produce.

    Raises:
        ValueError: If the kind is unknown.
    """
    if kind == "single":
        return tuple((w,) for w in load_data().single)
    if kind == "compound":
        return valid_compounds()
    if kind == "pair":
        return valid_pairs()
    if kind == "operation":
        return tuple(("operation", *p) for p in valid_pairs())
    raise ValueError(f"unknown code name kind {kind!r}; expected one of {', '.join(KINDS)}")


def _content_words(name: Name) -> tuple[str, ...]:
    # "operation" is a fixed prefix, not a chosen word, so it must not count as a repeat.
    return name[1:] if name[0] == "operation" else name


def generate(kind: str, count: int = 4, used: set[str] | None = None) -> list[Name]:
    """Draw distinct names of one kind.

    Args:
        kind: One of KINDS.
        count: How many names to draw.
        used: Words already used in this batch. Names that reuse one are skipped, and the words
            of each new name are added. Pass the same set across kinds to keep a whole batch
            free of repeats.

    Returns:
        The names, as word tuples.

    Raises:
        ValueError: If the kind is unknown.
        RuntimeError: If not enough distinct names can be found.
    """
    pool = candidates(kind)
    used = set() if used is None else used
    picked: list[Name] = []
    for _ in range(MAX_ATTEMPTS):
        if len(picked) == count:
            break
        name = secrets.choice(pool)
        words = _content_words(name)
        if any(w in used for w in words):
            continue
        used.update(words)
        picked.append(name)
    else:
        if len(picked) < count:
            raise RuntimeError(f"could only find {len(picked)} distinct {kind} names")
    return picked


def generate_all(count: int = 4) -> dict[str, list[Name]]:
    """Draw `count` names of every kind, with no word used twice across the batch.

    Args:
        count: Names per kind.

    Returns:
        Names keyed by kind, in KINDS order.
    """
    used: set[str] = set()
    return {kind: generate(kind, count, used) for kind in KINDS}


def format_name(name: Name, kind: str, case: str) -> str:
    """Render a name in the chosen case.

    Args:
        name: Word tuple from generate().
        kind: The kind the name came from; compound names join with no separator.
        case: One of CASES.

    Returns:
        The display string, such as "Wandering Tiger" or "wandering-tiger".

    Raises:
        ValueError: If the case is unknown.
    """
    if kind == "compound":
        words = ["".join(name)]
    else:
        words = list(name)
    if case == "title":
        return " ".join(w.capitalize() for w in words)
    if case == "upper":
        return " ".join(words).upper()
    if case == "lower":
        return " ".join(words)
    if case == "kebab":
        return "-".join(words)
    raise ValueError(f"unknown case {case!r}; expected one of {', '.join(CASES)}")
