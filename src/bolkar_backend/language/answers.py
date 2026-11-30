"""Turn one spoken answer into a typed field value, without guessing."""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from ..domain import places
from ..domain.models import FieldSpec, FieldType
from ..domain.validators import IFSC, validate
from .numbers import has_number, parse_digits, parse_number
from .text import contains, has_devanagari, normalise, skeleton, to_roman, tokens


class Outcome(StrEnum):
    VALUE = "value"
    PARTIAL = "partial"
    NEED_EXACT = "need_exact"
    INVALID = "invalid"
    UNCLEAR = "unclear"


@dataclass(frozen=True)
class Answer:
    outcome: Outcome
    value: Any = None


UNCLEAR = Answer(Outcome.UNCLEAR)

VAGUE = ["se kam", "se jyada", "se zyada", "se upar", "se neeche", "se adhik", "ke andar", "lagbhag", "karib", "kareeb",
         "aas paas", "less than", "more than", "under", "below", "above", "around", "about", "approximately",
         "से कम", "से ज्यादा", "से ऊपर", "से नीचे", "से अधिक", "के अंदर", "लगभग", "करीब", "आसपास", "आस पास"]
MONTHLY = ["mahine", "mahina", "maheene", "monthly", "month", "महीने", "महीना", "मंथली", "माह"]


def _words(text: str) -> set[str]:
    return set(tokens(text))


_NAME_FILLER = _words("mera meri naam name is my hai hain main i am ji haan shri shrimati "
                      "मेरा मेरी नाम है हैं मैं हूं जी हां श्री श्रीमती नेम")
_PLACE_FILLER = _words("main mai mein me mera meri zila jila district hai se hun hoon rehti rehta rahti rahta i live in am "
                       "from my is the मैं में मेरा मेरी जिला है से हूं रहती रहता डिस्ट्रिक्ट")
_LETTERS = {normalise(name): letter for name, letter in zip(
    "ए बी सी डी ई एफ जी एच आई जे के एल एम एन ओ पी क्यू आर एस टी यू वी डब्ल्यू एक्स वाई ज़ेड".split(),
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ")}


def parse(field: FieldSpec, text: str, partial: str = "") -> Answer:
    match field.type:
        case FieldType.AGE:
            return _checked(field, parse_number(text))
        case FieldType.MONEY:
            return _money(field, text)
        case FieldType.DIGITS:
            return _digits(field, text, partial)
        case FieldType.IFSC:
            return _ifsc(text)
        case FieldType.CHOICE:
            return _choice(field, text)
        case FieldType.DISTRICT:
            return _district(field, text)
        case FieldType.NAME:
            return _name(field, text)
        case _:
            return _checked(field, text.strip() or None)


def _checked(field: FieldSpec, value: Any) -> Answer:
    if value is None:
        return UNCLEAR
    return Answer(Outcome.VALUE, value) if validate(field, value) else Answer(Outcome.INVALID)


def _money(field: FieldSpec, text: str) -> Answer:
    if contains(text, VAGUE):
        return Answer(Outcome.NEED_EXACT)
    amount = parse_number(text)
    if amount is not None and contains(text, MONTHLY):
        amount *= 12
    return _checked(field, amount)


def _digits(field: FieldSpec, text: str, partial: str) -> Answer:
    heard = parse_digits(text)
    if not heard:
        return UNCLEAR
    digits = partial + heard
    if len(digits) < (field.min_digits or 1):
        return Answer(Outcome.PARTIAL, digits)
    return _checked(field, digits)


def _ifsc(text: str) -> Answer:
    compact = ""
    for word in tokens(text):
        if word in _LETTERS:
            compact += _LETTERS[word]
        elif word.isascii() and (word.isdigit() or not has_number(word) or len(word) > 5):
            compact += word.upper()
        else:
            compact += _spelled(word) or parse_digits(word)
    match = IFSC.search(compact)
    return Answer(Outcome.VALUE, match[0]) if match else Answer(Outcome.INVALID if len(compact) > 4 else Outcome.UNCLEAR)


def _spelled(word: str) -> str:
    """एसबीआईएन -> SBIN: letter names run together into one word."""
    out = ""
    while word:
        name = next((n for n in sorted(_LETTERS, key=len, reverse=True) if word.startswith(n)), None)
        if name is None:
            return ""
        out, word = out + _LETTERS[name], word[len(name):]
    return out


def _choice(field: FieldSpec, text: str) -> Answer:
    hits = [c.value for c in field.choices if contains(text, [c.value, *c.label.values(), *c.aliases])]
    return Answer(Outcome.VALUE, hits[0]) if len(hits) == 1 else UNCLEAR


def _district(field: FieldSpec, text: str) -> Answer:
    known = places.names()
    exact = [(len(en), en) for en, hi in known.items() if contains(text, [en, hi])]
    if exact:
        return Answer(Outcome.VALUE, max(exact)[1])
    alias = next((name for alias, name in places.ALIASES.items() if contains(text, [alias])), None)
    if alias:
        return Answer(Outcome.VALUE, alias)
    rest = " ".join(w for w in tokens(text) if w not in _PLACE_FILLER)
    close = [en for en in known if rest and skeleton(en) == skeleton(rest)]
    if len(close) == 1:
        return Answer(Outcome.VALUE, close[0])
    return _checked(field, _title(rest)) if 0 < len(rest.split()) <= 3 else UNCLEAR


def _name(field: FieldSpec, text: str) -> Answer:
    words = [w for w in tokens(text) if w not in _NAME_FILLER]
    return _checked(field, _title(" ".join(words))) if 0 < len(words) <= 5 else UNCLEAR


def _title(text: str) -> str:
    return (to_roman(text) if has_devanagari(text) else text).title()
