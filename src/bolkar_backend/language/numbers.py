"""Spoken Hindi, Hinglish and English numbers to integers and digit strings."""

import re

from .text import tokens

_HINDI = """शून्य एक दो तीन चार पांच छह सात आठ नौ
दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस
बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस
तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस
चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास
पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ
साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर
सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी
अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी
नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे""".split()

_ROMAN = """shunya/sunya/zero ek do teen/tin chaar/char paanch/panch/paach chhah/chhe/chah/che saat/sat aath/ath nau
das gyarah/gyara barah/bara terah/tera chaudah/chauda pandrah/pandra solah/sola satrah/satra atharah/athara unnis
bees/bis ikkis/ikkees bais/baees teis/teees chaubis/chaubees pachis/pachees/pacchis chhabbis/chabbis sattais atthais unatis/untis
tees/tis ikattis/iktis battis/battees taintis/tentis chauntis/chautis paintis chhattis/chattis saintis adtis/artis untalis
chalis/chalees iktalis bayalis taintalis chavalis/chauvalis paintalis chhiyalis saintalis adtalis unchas
pachas/pachaas ikyavan bavan/baavan tirpan/tirepan chauvan pachpan chhappan/chappan sattavan atthavan unsath
saath/sath/saanth iksath basath tirsath chaunsath/chausath painsath/paisath chhiyasath sadsath/sarsath adsath/arsath unhattar
sattar/satar ikhattar bahattar tihattar chauhattar pachhattar/pachattar chhihattar satattar/sathattar athattar/athhattar unasi/unyasi
assi/asi ikyasi bayasi tirasi chaurasi pachasi chhiyasi sattasi atthasi navasi
nabbe/nabbey ikyanave banave tiranave chauranave pachanave chhiyanave sattanave atthanave ninyanave""".split()

_ENGLISH = """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen
seventeen eighteen nineteen""".split()
_ENGLISH_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_SPELLINGS = {
    "ज़ीरो": 0, "छः": 6, "छ": 6, "छे": 6, "पैसठ": 65, "छाछठ": 66, "उन्नासी": 79, "बाइस": 22, "पंद्रा": 15, "पन्द्रह": 15,
    "वन": 1, "टू": 2, "थ्री": 3, "फोर": 4, "फाइव": 5, "सिक्स": 6, "सेवन": 7, "एट": 8, "नाइन": 9, "टेन": 10,
    "सिक्सटी": 60, "सेवेंटी": 70, "एटी": 80,
}


def _table(values: dict[str, float]) -> dict[str, float]:
    return {tokens(word)[0]: n for words, n in values.items() for word in words.split("/")}


WORDS: dict[str, int] = {
    **{tokens(w)[0]: n for n, w in enumerate(_HINDI)},
    **{v: n for n, w in enumerate(_ROMAN) for v in w.split("/")},
    **{w: n for n, w in enumerate(_ENGLISH)},
    **{w: n for n, w in zip(range(20, 100, 10), _ENGLISH_TENS)},
    **_table(_SPELLINGS),
}
SCALES = _table({"sau/hundred/सौ/हंड्रेड": 100, "hazar/hazaar/hajar/hajaar/thousand/हज़ार/थाउजेंड": 1_000,
                 "lakh/lac/lakhs/laakh/लाख": 100_000, "crore/karod/करोड़": 10_000_000})
FRACTIONS = _table({"dedh/ded/derh/डेढ़": 1.5, "dhai/adhai/ढाई/अढ़ाई": 2.5, "aadha/adha/half/आधा": 0.5})
OFFSETS = _table({"sava/sawa/सवा": 0.25, "sadhe/saadhe/साढ़े": 0.5, "paune/पौने": -0.25})
REPEATS = _table({"double/डबल": 2, "triple/ट्रिपल": 3})
_JOINERS = {"and", "aur", "और"}


def parse_number(text: str) -> int | None:
    """The number in the text, or None when it is missing or ambiguous."""
    total, current, offset = 0.0, None, 0.0
    smallest_scale = float("inf")
    for word in _units(text):
        if word in SCALES:
            scale = SCALES[word]
            amount = ((1.0 if current is None else current) + offset) * scale
            offset = 0.0
            if scale == 100:
                current = amount
                continue
            if scale >= smallest_scale:
                return None
            total, current, smallest_scale = total + amount, None, scale
        elif word in OFFSETS:
            offset = OFFSETS[word]
        elif (value := _value(word)) is not None:
            if current is not None and not _can_join(current, value):
                return None  # e.g. "sattar bahattar": ask again instead of guessing
            current = (current or 0) + value
    if offset or (current is None and not total):
        return None
    result = total + (current or 0)
    return int(result) if float(result).is_integer() else None


def has_number(text: str) -> bool:
    return any(_value(w) is not None for w in _units(text))


def parse_digits(text: str) -> str:
    """Digit string from "1234 5678", "ek do teen", "double five" or a mix."""
    out, repeat = "", 1
    for word in _units(text):
        if word in REPEATS:
            repeat = int(REPEATS[word])
            continue
        digits = word if word.isascii() and word.isdigit() else str(WORDS.get(word, ""))
        out, repeat = out + digits * repeat, 1
    return out


def _units(text: str) -> list[str]:
    spaced = re.sub(r"(?<=\d)(?=[^\W\d])", " ", " ".join(tokens(text)))
    return [w for w in spaced.split() if w not in _JOINERS]


def _value(word: str) -> float | None:
    if word in FRACTIONS:
        return FRACTIONS[word]
    if re.fullmatch(r"[0-9]+(\.[0-9]+)?", word):
        return float(word)
    return WORDS.get(word)




def _can_join(current: float, value: float) -> bool:
    ends_in_hundred = current >= 100 and current % 100 == 0 and value < 100
    ends_in_ten = current % 100 >= 20 and current % 10 == 0 and 0 < value < 10
    return ends_in_hundred or ends_in_ten
