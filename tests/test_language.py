import pytest

from bolkar_backend.domain.models import FieldSpec
from bolkar_backend.language import intents, phrases
from bolkar_backend.language.answers import Outcome, parse
from bolkar_backend.language.numbers import parse_digits, parse_number
from bolkar_backend.language.text import skeleton, to_roman


def field(type_, **extra):
    return FieldSpec(id="x", type=type_, label={"en": "x"}, **extra)


@pytest.mark.parametrize("said,value", [
    ("Sattar saal", 70), ("सत्तर साल", 70), ("साठ साल", 60), ("पैंसठ", 65), ("७० साल", 70), ("seventy five", 75),
    ("70 years", 70), ("70साल", 70), ("dedh lakh", 150000), ("डेढ़ लाख", 150000), ("ढाई लाख", 250000),
    ("एक लाख पचास हज़ार", 150000), ("1.5 लाख", 150000), ("₹1,50,000", 150000), ("sadhe teen lakh", 350000),
    ("sava lakh", 125000), ("paune do lakh", 175000), ("2 lakh 50 thousand", 250000), ("ek sau bees", 120),
    ("one hundred and twenty five thousand", 125000), ("das hazar paanch sau", 10500),
    ("sattar bahattar", None), ("pata nahi", None), ("sadhe", None),
])
def test_numbers(said, value):
    assert parse_number(said) == value


def test_digits_mix_words_and_figures():
    assert parse_digits("double five ek do तीन 1234") == "551231234"


@pytest.mark.parametrize("said", ["do lakh se kam", "दो लाख से कम", "2 लाख से ज़्यादा", "less than two lakh", "लगभग एक लाख"])
def test_vague_income_asks_for_exact_amount(said):
    assert parse(field("money"), said).outcome == Outcome.NEED_EXACT


def test_monthly_income_becomes_yearly():
    assert parse(field("money"), "महीने का दस हज़ार").value == 120000


def test_aadhaar_accumulates_and_checks_length():
    aadhaar = field("digits", min_digits=12, max_digits=12)
    assert parse(aadhaar, "2345 6789").outcome == Outcome.PARTIAL
    assert parse(aadhaar, "एक दो तीन चार", "23456789").value == "234567891234"
    assert parse(aadhaar, "1234567890123").outcome == Outcome.INVALID


@pytest.mark.parametrize("said", ["SBIN0001234", "S B I N 0 0 0 1 2 3 4", "एसबीआईएन 0001234", "sbin zero zero zero one two three four",
                                  "एस बी आई एन ज़ीरो ज़ीरो ज़ीरो एक दो तीन चार"])
def test_ifsc(said):
    assert parse(field("ifsc"), said).value == "SBIN0001234"


@pytest.mark.parametrize("said,value", [("मैं लखनऊ में रहती हूँ", "Lucknow"), ("seetapur", "Sitapur"), ("कानपुर देहात", "Kanpur Dehat"),
                                        ("कानपुर", "Kanpur Nagar"), ("Patna", "Patna"), ("बनारस", "Varanasi")])
def test_district(said, value):
    assert parse(field("district"), said).value == value


@pytest.mark.parametrize("said", ["मेरा नाम कमला देवी है", "mera naam Kamla Devi hai", "my name is Kamla Devi"])
def test_name(said):
    assert parse(field("name"), said).value == "Kamla Devi"


def test_gender_matches_only_one_choice():
    choice = field("choice", choices=[{"value": "female", "label": {"hi": "महिला"}, "aliases": ["aurat"]},
                                      {"value": "male", "label": {"hi": "पुरुष"}}])
    assert parse(choice, "main aurat hun").value == "female"
    assert parse(choice, "महिला या पुरुष").outcome == Outcome.UNCLEAR


def test_name_skeleton_ignores_spelling():
    assert skeleton("Kamala Devi") == skeleton("कमला देवी") == skeleton("Kamla Devee")
    assert skeleton("Kamla Devi") != skeleton("Vimla Devi")
    assert to_roman("सुनीता शर्मा") == "suneeta sharma"


@pytest.mark.parametrize("said", ["haan", "ha ji", "sahi hai", "yes", "हाँ", "हां जी", "सही है", "जी हाँ"])
def test_yes(said):
    assert intents.is_yes(said) and not intents.is_no(said)


@pytest.mark.parametrize("said", ["nahi", "galat", "no", "नहीं", "ग़लत है", "sahi nahi hai", "सही नहीं है", "not correct"])
def test_no(said):
    assert intents.is_no(said) and not intents.is_yes(said)


def test_submit_phrase():
    assert intents.is_submit("haan, submit karo") and intents.is_submit("हाँ सबमिट करो")
    assert not intents.is_submit("submit mat karo") and not intents.is_submit("haan")


@pytest.mark.parametrize("said,lang", [("Hindi", "hi"), ("हिंदी", "hi"), ("अंग्रेज़ी", "en"), ("English please", "en"), ("हिंग्लिश", "hinglish"),
                                       ("मुझे पेंशन चाहिए", "hi"), ("मुझे pension चाहिए", "hinglish"), ("mujhe pension chahiye", "hinglish"),
                                       ("I want a pension", "en")])
def test_language(said, lang):
    assert intents.detect_language(said) == lang


def test_readback_formats():
    assert phrases.digit_groups("234567891234") == "2345 6789 1234"
    assert phrases.digit_groups("23456789", spoken=True) == "2 3 4 5, 6 7 8 9"
    assert phrases.money(150000, "hi") == "₹1,50,000"
    assert phrases.money(150000, "hi", spoken=True) == "1 लाख 50 हज़ार रुपये"


def test_every_phrase_exists_in_every_language():
    assert all(set(t) == set(phrases.LANGUAGES) and all(t.values()) for t in phrases.CATALOG.values())
