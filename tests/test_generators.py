import base64
import math
import re

import pytest

from keyrex import generators as g


def test_eff_wordlist_size() -> None:
    words = g.load_eff_wordlist()
    assert len(words) == 7776
    assert len(set(words)) == 7776


def test_simple_phrase_entropy() -> None:
    res = g.simple_phrase(capitalize=True, include_number=True, include_symbol=True)
    expected = math.log2(len(g.ADJECTIVES) * len(g.NOUNS) * 100 * len(g.SYMBOLS))
    assert res.entropy == pytest.approx(expected)
    assert res.value[0].isupper()


@pytest.mark.parametrize("length", [8, 20, 64])
def test_true_random_length_and_charset(length: int) -> None:
    res = g.true_random(False, False, True, False, length)
    assert re.fullmatch(r"[0-9]+", res.value)
    assert len(res.value) == length
    assert res.entropy == pytest.approx(math.log2(10) * length)


def test_true_random_falls_back_to_lower() -> None:
    res = g.true_random(False, False, False, False, 16)
    assert re.fullmatch(r"[a-z]{16}", res.value)


def test_diceware() -> None:
    res = g.diceware(6, "-")
    assert len(res.value.split("-")) >= 6  # EFF words may themselves contain hyphens
    assert res.entropy == pytest.approx(math.log2(7776) * 6)


def test_combination() -> None:
    res = g.combination(["noun", "number", "letters"], ".", capitalize=False)
    noun, num, letters = res.value.split(".")
    assert noun in g.NOUNS
    assert 0 <= int(num) < 100
    assert re.fullmatch(r"[a-z]{3}", letters)
    expected = math.log2(len(g.NOUNS)) + math.log2(100) + 3 * math.log2(26)
    assert res.entropy == pytest.approx(expected)


@pytest.mark.parametrize("bits", [128, 192, 256, 512])
def test_encryption_key(bits: int) -> None:
    hex_key = g.encryption_key(bits, "hex")
    assert len(bytes.fromhex(hex_key.value)) == bits // 8
    b64_key = g.encryption_key(bits, "base64")
    assert len(base64.b64decode(b64_key.value)) == bits // 8
    assert hex_key.entropy == bits


def test_analyze_empty() -> None:
    assert g.analyze_password("") is None


def test_dictionary_pattern_penalised() -> None:
    a = g.analyze_password("password123")
    assert a is not None
    assert a.dictionary_hit == "password"
    assert a.entropy < 30
    assert any(w.level == "bad" and "password" in w.text for w in a.warnings)


def test_repetition_penalised() -> None:
    a = g.analyze_password("aaaaaaaaaa")
    assert a is not None
    assert a.entropy < 10
    assert any("same" in w.text for w in a.warnings)


def test_more_distinct_characters_than_pool() -> None:
    # 70 distinct CJK characters plus a repeat; the estimated pool is only 64.
    pwd = "".join(chr(0x4E00 + i) for i in range(70)) + chr(0x4E00)
    a = g.analyze_password(pwd)
    assert a is not None
    assert a.entropy == a.raw_entropy == pytest.approx(6 * 71)


def test_short_password_warning() -> None:
    a = g.analyze_password("Ab1!")
    assert a is not None
    assert a.warnings[0].level == "bad"


def test_strong_password() -> None:
    a = g.analyze_password("Xk9#mQ2$vL7&pR4!")
    assert a is not None
    assert g.strength_info(a.entropy)[0] == "Strong"
    assert a.crack_times[-1].tier >= 4


def test_huge_entropy_does_not_overflow() -> None:
    a = g.analyze_password(g.true_random(True, True, True, True, 300).value)
    assert a is not None
    assert a.entropy > 1000
    assert a.crack_times[0].text == "Heat death of the universe"


@pytest.mark.parametrize("seconds,text", [
    (0.5, "Instant"), (30, "30 sec"), (120, "2 min"), (7200, "2 hr"),
    (86400 * 3, "3 days"), (float("inf"), "Heat death of the universe"),
])
def test_format_crack_time(seconds: float, text: str) -> None:
    assert g.format_crack_time(seconds)[0] == text
