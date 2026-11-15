import tomllib
from importlib.resources import files

import pytest

from keyrex import codenames as cn


def _raw() -> dict[str, object]:
    text = files("keyrex").joinpath("data/codenames.toml").read_text(encoding="utf-8")
    return tomllib.loads(text)


def test_bundled_data_loads() -> None:
    data = cn.load_data()
    assert sum(map(len, data.adjectives.values())) >= 100
    assert sum(map(len, data.nouns.values())) >= 200
    assert len(data.single) >= 100


def test_every_kind_has_a_large_pool() -> None:
    for kind in cn.KINDS:
        assert len(cn.candidates(kind)) >= 100


def test_pairs_follow_tag_rules() -> None:
    data = cn.load_data()
    adj_tag = {w: t for t, ws in data.adjectives.items() for w in ws}
    noun_tag = {w: t for t, ws in data.nouns.items() for w in ws}
    for adj, noun in cn.valid_pairs():
        assert noun_tag[noun] in data.compat[adj_tag[adj]], (adj, noun)
        assert not cn.shares_root(adj, noun), (adj, noun)
        assert (adj, noun) not in data.blocked_pairs


def test_tag_rules_exclude_nonsense() -> None:
    pairs = set(cn.valid_pairs())
    assert ("wandering", "tiger") in pairs
    assert ("wandering", "anvil") not in pairs  # motion does not fit tools
    assert ("loyal", "storm") not in pairs  # character does not fit weather
    assert ("frozen", "glacier") not in pairs  # blocked as redundant


def test_compounds_follow_rules() -> None:
    data = cn.load_data()
    for prefix, suffix in cn.valid_compounds():
        assert not cn.shares_root(prefix, suffix)
        assert prefix[-1] != suffix[0]
        assert prefix + suffix not in data.blocked_compounds


@pytest.mark.parametrize(("a", "b"), [
    ("storm", "stormy"), ("hunting", "hunter"), ("hawk", "nighthawk"), ("ash", "ashen"),
])
def test_shares_root(a: str, b: str) -> None:
    assert cn.shares_root(a, b)
    assert cn.shares_root(b, a)


def test_shares_root_negative() -> None:
    assert not cn.shares_root("wandering", "tiger")


def test_generate_all_has_no_repeated_words() -> None:
    for _ in range(50):
        batch = cn.generate_all()
        assert list(batch) == list(cn.KINDS)
        words: list[str] = []
        for kind, names in batch.items():
            assert len(names) == 4
            for name in names:
                words.extend(name[1:] if kind == "operation" else name)
        assert len(words) == len(set(words))


def test_generate_raises_when_pool_is_too_small() -> None:
    with pytest.raises(RuntimeError):
        cn.generate("single", len(cn.load_data().single) + 1)


@pytest.mark.parametrize(("name", "kind", "case", "expected"), [
    (("wandering", "tiger"), "pair", "title", "Wandering Tiger"),
    (("wandering", "tiger"), "pair", "upper", "WANDERING TIGER"),
    (("wandering", "tiger"), "pair", "lower", "wandering tiger"),
    (("wandering", "tiger"), "pair", "kebab", "wandering-tiger"),
    (("storm", "hawk"), "compound", "title", "Stormhawk"),
    (("storm", "hawk"), "compound", "kebab", "stormhawk"),
    (("operation", "silent", "harbor"), "operation", "title", "Operation Silent Harbor"),
    (("granite",), "single", "upper", "GRANITE"),
])
def test_format_name(name: cn.Name, kind: str, case: str, expected: str) -> None:
    assert cn.format_name(name, kind, case) == expected


def test_unknown_kind_and_case() -> None:
    with pytest.raises(ValueError):
        cn.candidates("bogus")
    with pytest.raises(ValueError):
        cn.format_name(("a",), "single", "camel")


def test_parse_rejects_duplicate_word() -> None:
    raw = _raw()
    raw["adjectives"]["color"] += " wandering"  # type: ignore[index]
    with pytest.raises(ValueError, match="both"):
        cn.parse_data(raw)


def test_parse_rejects_unknown_noun_tag() -> None:
    raw = _raw()
    raw["compat"]["color"] = ["animal", "vehicle"]  # type: ignore[index]
    with pytest.raises(ValueError, match="unknown noun tags"):
        cn.parse_data(raw)


def test_parse_rejects_bad_word() -> None:
    raw = _raw()
    raw["nouns"]["animal"] += " Tiger2"  # type: ignore[index]
    with pytest.raises(ValueError, match="lowercase"):
        cn.parse_data(raw)
