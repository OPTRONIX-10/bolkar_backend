"""Commands understood on every screen, checked before any answer parsing."""

from ..domain.models import Scheme
from .text import contains, has_devanagari, normalise, tokens

NO = ["nahi", "nahin", "nahee", "nai", "galat", "no", "nope", "wrong", "not", "mat",
      "नहीं", "नही", "गलत", "ना", "नो", "मत"]
YES = ["haan", "han", "ha", "haa", "ji", "haanji", "yes", "yeah", "yep", "ok", "okay", "sahi", "theek", "thik", "correct",
       "right", "bilkul", "हां", "हा", "जी", "सही", "ठीक", "यस", "ओके", "बिल्कुल"]
SUBMIT = ["submit", "jama", "bhej", "bhejo", "सबमिट", "जमा", "भेज", "भेजो"]
REPEAT = ["repeat", "dobara boliye", "dobara bolo", "phir se boliye", "phir se bolo", "fir se bolo", "dobara sunao",
          "फिर से बोलो", "फिर से बोलिए", "दोबारा बोलिए", "दोबारा बोलो", "दोबारा सुनाओ", "रिपीट"]
BACK = ["go back", "back", "peeche", "piche", "wapas", "पीछे", "वापस", "बैक"]
CHANGE = ["badlo", "badal do", "badalna", "badaliye", "change", "sahi karo", "theek karo", "galat hai", "edit", "correct my",
          "बदलो", "बदल दो", "बदलना", "बदलिए", "चेंज", "ठीक करो", "सही करो", "गलत है"]
LANGUAGE = ["bhasha", "language", "भाषा", "लैंग्वेज"]

_YES_FILLER = {normalise(w) for w in [*YES, "hai", "है", "hain", "please"]}
_HINDI_WORDS = {"hai", "mera", "meri", "mujhe", "chahiye", "ka", "ki", "ke", "haan", "nahi", "mein", "main", "wali", "wala",
                "boliye", "karna", "namaste"}


def is_no(text: str) -> bool:
    return contains(text, NO)


def is_yes(text: str) -> bool:
    """A short, purely affirmative reply. "haan lekin umar 72" is not a plain yes."""
    words = tokens(text)
    return bool(words) and not is_no(text) and contains(text, YES) and all(w in _YES_FILLER for w in words)


def is_submit(text: str) -> bool:
    return not is_no(text) and contains(text, SUBMIT)


def is_repeat(text: str) -> bool:
    return contains(text, REPEAT)


def is_back(text: str) -> bool:
    return contains(text, BACK)


def wants_language_change(text: str) -> bool:
    return contains(text, CHANGE) and contains(text, LANGUAGE)


def correction_target(text: str, scheme: Scheme) -> str | None:
    """Target named by a command such as "nahi, umar badlo"; longest alias wins."""
    return target_in(text, scheme) if contains(text, CHANGE) else None


def target_in(text: str, scheme: Scheme) -> str | None:
    hits = [(len(alias), target) for target, aliases in _targets(scheme).items()
            for alias in aliases if contains(text, [alias])]
    return max(hits)[1] if hits else None


def _targets(scheme: Scheme) -> dict[str, list[str]]:
    fields = {f"field:{f.id}": [*f.aliases, *f.label.values()] for f in scheme.fields}
    return fields | {f"doc:{d.id}": [*d.aliases, *d.label.values()] for d in scheme.documents}


def detect_language(text: str) -> str | None:
    words = set(tokens(text))
    if not words:
        return None
    if contains(text, ["hinglish", "mix", "हिंग्लिश", "मिक्स"]):
        return "hinglish"
    if contains(text, ["english", "angrezi", "angreji", "अंग्रेजी", "इंग्लिश"]):
        return "en"
    if contains(text, ["hindi", "हिंदी", "हिन्दी"]):
        return "hi"
    if has_devanagari(text):
        return "hinglish" if any(w.isascii() and w.isalpha() for w in words) else "hi"
    return "hinglish" if words & _HINDI_WORDS else "en"
