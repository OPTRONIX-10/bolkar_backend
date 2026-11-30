"""Normalise speech-recogniser output, which may be Devanagari, Roman or both."""

import re
import unicodedata

_CONSONANTS = dict(zip(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ",
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l".split(),
))
_VOWELS = dict(zip("अआइईउऊऋएऐओऔऑऍ", "a aa i ee u oo ri e ai o au o e".split()))
_SIGNS = dict(zip("ािीुूृेैोौॉॅ", "aa i ee u oo ri e ai o au o e".split()))
_NUKTA_FORMS = {"ज": "z", "फ": "f", "ड": "r", "ढ": "rh", "क": "q"}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUKTA, _VIRAMA = "़", "्"


def has_devanagari(text: str) -> bool:
    return any("ऀ" <= c <= "ॿ" for c in text)


def normalise(text: str) -> str:
    """Lower-case, punctuation-free text with ASCII digits and unified Devanagari spelling."""
    text = unicodedata.normalize("NFD", text).translate(_DIGITS).casefold()
    text = text.replace("ँ", "ं")
    text = re.sub(f"[{_NUKTA}‌‍]", "", text)
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(r"[^\w\s.ऀ-ॿ]|[।॥_]|(?<!\d)\.|\.(?!\d)", " ", text)
    return " ".join(text.split())


def tokens(text: str) -> list[str]:
    return normalise(text).split()


def contains(text: str, phrases: list[str]) -> bool:
    """Whole-word phrase match on normalised text."""
    padded = f" {normalise(text)} "
    return any(f" {key} " in padded for key in map(normalise, phrases) if key)


def to_roman(text: str) -> str:
    return " ".join(_word_to_roman(w) for w in unicodedata.normalize("NFD", text).split())


def _word_to_roman(word: str) -> str:
    units: list[list[str]] = []  # [consonant, vowel]; an inherent vowel is marked "*"
    for i, char in enumerate(word):
        if char in _CONSONANTS:
            with_nukta = word[i + 1:i + 2] == _NUKTA
            units.append([(_NUKTA_FORMS.get(char) if with_nukta else None) or _CONSONANTS[char], "*"])
        elif char in _SIGNS and units:
            units[-1][1] = _SIGNS[char]
        elif char == _VIRAMA and units:
            units[-1][1] = ""
        elif char in _VOWELS:
            units.append(["", _VOWELS[char]])
        elif char in "ँं":
            units.append(["n", ""])
        elif char not in _NUKTA + "ः":
            units.append([char, ""])
    for n, unit in enumerate(units):
        if unit[1] == "*":
            unit[1] = "" if _drops_schwa(units, n) else "a"
    roman = "".join(c + v for c, v in units)
    roman = re.sub(r"(ee|oo)$", lambda m: {"ee": "i", "oo": "u"}[m[0]], roman)
    return roman.replace("aa", "a")


def _drops_schwa(units: list[list[str]], n: int) -> bool:
    if n == len(units) - 1:
        return len(units) > 1
    if n == 0:
        return False
    # Between two full syllables the vowel is silent: कमला -> kamla.
    return bool(units[n - 1][1] and units[n + 1][0] and units[n + 1][1] not in ("", "*"))


_FOLDS = (("chh", "c"), ("sh", "s"), ("ph", "f"), ("bh", "b"), ("dh", "d"), ("th", "t"), ("kh", "k"), ("gh", "g"),
          ("ch", "c"), ("jh", "j"), ("w", "v"), ("z", "j"), ("q", "k"), ("y", "i"))


def skeleton(text: str) -> str:
    """Spelling-tolerant key: Kamla, Kamala and कमला share one skeleton."""
    roman = to_roman(text).casefold()
    for old, new in _FOLDS:
        roman = roman.replace(old, new)
    words = [re.sub(r"(?<=.)[aeiou]", "", re.sub(r"[^a-z]", "", w)) for w in roman.split()]
    return " ".join(re.sub(r"(.)\1+", r"\1", w) for w in words if w)
