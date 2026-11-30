"""The conversation, one small class per screen.

`prompt` says what to show and speak, `match` maps speech to one of the screen's options and
`choose` acts on an option, so voice and tapping always share the same path.
"""

import secrets
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from ..domain import places, rules
from ..domain.cross_check import find_mismatches
from ..domain.models import Application, Discrepancy, FieldSpec, FieldType
from ..domain.validators import validate
from ..language import intents, phrases
from ..language.answers import Outcome, parse
from ..language.numbers import parse_digits
from ..language.text import contains
from .session import Option, Prompt, ReviewRow, ReviewSection, Session, TapInput

if TYPE_CHECKING:
    from .engine import Engine

YES = ("yes", "yes", "check", "positive")
NO = ("no", "no", "edit", "neutral")


class Step(ABC):
    """`remember` controls whether "go back" may return to this screen."""

    remember = True

    def __init__(self, engine: "Engine"):
        self.engine = engine

    @abstractmethod
    def prompt(self, s: Session, p: Prompt) -> None: ...

    def match(self, s: Session, text: str) -> str | None:
        if intents.is_no(text):
            return "no"
        return "yes" if intents.is_yes(text) else None

    def choose(self, s: Session, option: str) -> None:
        raise NotImplementedError

    def answer(self, s: Session, text: str) -> None:
        option = self.match(s, text)
        known = {o.id for o in self.engine.prompt_options(s)}
        if option in known:
            self.choose(s, option)
        else:
            s.fail("unclear")


class Language(Step):
    def prompt(self, s, p):
        p.icon = "translate"
        for key, lang in (("greeting_hi", "hi"), ("greeting_en", "en")):
            text = phrases.say(key, lang)
            p.add(text, text, lang)
        p.options = [Option(id="hi", label="हिंदी", icon="translate"), Option(id="en", label="English", icon="translate"),
                     Option(id="hinglish", label="Hinglish", icon="translate")]

    def match(self, s, text):
        return intents.detect_language(text)

    def choose(self, s, option):
        s.language = option
        if s.application:
            s.application.language = option
            self.engine.advance(s)
        else:
            s.goto("scheme")


class ChooseScheme(Step):
    def prompt(self, s, p):
        p.icon = "search"
        schemes = self.engine.store.schemes(published_only=True)
        p.say(s, "ask_scheme" if schemes else "no_schemes")
        p.options = [Option(id=x.id, label=phrases.pick(x.name, s.language), icon=x.icon) for x in schemes]

    def match(self, s, text):
        hits = {x.id: max((len(a) for a in [*x.aliases, *x.name.values()] if contains(text, [a])), default=0)
                for x in self.engine.store.schemes(published_only=True)}
        best = max(hits.values(), default=0)
        winners = [i for i, score in hits.items() if score and score == best]
        return winners[0] if len(winners) == 1 else None

    def choose(self, s, option):
        s.goto("confirm_scheme", option)


class ConfirmScheme(Step):
    remember = False

    def prompt(self, s, p):
        scheme = self.engine.store.scheme(s.arg)
        p.icon, p.title = scheme.icon, phrases.pick(scheme.name, s.language)
        p.say(s, "confirm_scheme", name=scheme.name).choices(s, YES, NO)

    def choose(self, s, option):
        if option == "no":
            s.goto("scheme", remember=False)
            return
        s.scheme = self.engine.store.scheme(s.arg)
        s.application = Application(citizen_id=s.citizen_id, scheme_id=s.scheme.id, scheme_name=s.scheme.name, language=s.language)
        s.resubmitting, s.queue, s.accepted = None, [], frozenset()
        self.engine.advance(s)


class AskField(Step):
    def prompt(self, s, p):
        field = s.scheme.field(s.arg)
        p.icon, p.title = field.icon, phrases.pick(field.label, s.language)
        p.value = phrases.digit_groups(s.partial)
        p.tap, p.tap_open = _tap_input(field, s.language), s.failures >= 2
        if field.question:
            voice = phrases.voice(s.language)
            p.add(phrases.pick(field.question, s.language), phrases.pick(field.question, voice), voice)
        else:
            p.say(s, "ask_field", item=field.label)

    def answer(self, s, text):
        field = s.scheme.field(s.arg)
        result = parse(field, text, s.partial)
        outcome, value = result.outcome, result.value
        if outcome == Outcome.UNCLEAR:
            value = self.engine.interpret(field, text)
            outcome = Outcome.VALUE if value is not None else outcome
        else:
            self.engine.store.audit("answer_parsed", "deterministic", session=s.id, field=field.id, heard=text, value=value,
                                    outcome=outcome)
        match outcome:
            case Outcome.VALUE:
                s.draft = value
                s.goto("confirm_field", field.id)
            case Outcome.PARTIAL:
                s.partial = value
                s.notify("partial", value=phrases.digit_groups(value), spoken={"value": phrases.digit_groups(value, spoken=True)})
            case Outcome.NEED_EXACT:
                s.notify("need_exact")
            case Outcome.INVALID:
                s.partial = ""
                s.fail("invalid", item=field.label)
            case _:
                s.fail("unclear")


class ConfirmField(Step):
    remember = False

    def prompt(self, s, p):
        field = s.scheme.field(s.arg)
        shown, spoken = (phrases.field_value(field, s.draft, s.language, spoken=x) for x in (False, True))
        key = f"confirm_{field.type}" if f"confirm_{field.type}" in phrases.CATALOG else "confirm_field"
        p.icon, p.title, p.value = field.icon, phrases.pick(field.label, s.language), shown
        p.say(s, key, item=field.label, value=shown, spoken={"value": spoken}).choices(s, YES, NO)

    def answer(self, s, text):
        # "nahi, bahattar saal": take the new value, and confirm that one too.
        field = s.scheme.field(s.arg)
        if not intents.is_yes(text) and field.type in (FieldType.AGE, FieldType.MONEY):
            fresh = parse(field, text)
            if fresh.outcome == Outcome.VALUE and fresh.value != s.draft:
                s.draft = fresh.value
                return
        super().answer(s, text)

    def choose(self, s, option):
        if option == "no":
            s.notify("retry")
            s.goto("ask_field", s.arg, remember=False)
            return
        s.application.values[s.arg] = s.draft
        self.engine.done(s, f"field:{s.arg}")


class AskDocument(Step):
    def prompt(self, s, p):
        doc = s.scheme.document(s.arg)
        p.icon, p.title = doc.icon, phrases.pick(doc.label, s.language)
        p.say(s, "ask_document", item=doc.label)
        p.choices(s, ("digilocker", "digilocker", "cloud_download", "neutral"), ("upload", "upload", "photo_library", "neutral"),
                  ("camera", "camera", "photo_camera", "neutral"))

    def match(self, s, text):
        words = {"digilocker": ["digilocker", "digi locker", "locker", "डिजिलॉकर", "डिजिलाकर", "डिजी लॉकर", "डीजी लॉकर", "लॉकर"],
                 "camera": ["camera", "kamra", "dikhana", "dikhati", "dikhata", "show", "paper", "कैमरा", "कैमरे", "दिखाना", "दिखाती", "दिखाता"],
                 "upload": ["upload", "photo", "gallery", "अपलोड", "फोटो", "गैलरी"]}
        return next((option for option, said in words.items() if contains(text, said)), None)

    def choose(self, s, option):
        s.goto("consent" if option == "digilocker" else option, s.arg)


class Consent(Step):
    remember = False

    def prompt(self, s, p):
        doc = s.scheme.document(s.arg)
        p.icon, p.title = "verified_user", phrases.pick(doc.label, s.language)
        p.value = phrases.say("digilocker_mock", s.language)
        p.say(s, "digilocker_consent", item=doc.label).choices(s, ("yes", "allow", "check", "positive"), ("no", "deny", "close", "neutral"))

    def choose(self, s, option):
        if option == "no":
            s.goto("ask_document", s.arg, remember=False)
        else:
            self.engine.fetch_digilocker(s)


class Upload(Step):
    remember = False

    def prompt(self, s, p):
        doc = s.scheme.document(s.arg)
        p.icon, p.title, p.input = doc.icon, phrases.pick(doc.label, s.language), "upload"
        p.say(s, "ask_upload", item=doc.label)


class Camera(Step):
    remember = False

    def prompt(self, s, p):
        doc = s.scheme.document(s.arg)
        p.icon, p.title, p.input = doc.icon, phrases.pick(doc.label, s.language), "camera"
        p.say(s, "ask_camera", item=doc.label)


class ConfirmDocument(Step):
    remember = False

    def prompt(self, s, p):
        doc, data = s.scheme.document(s.arg), s.pending_document
        voice = phrases.voice(s.language)
        rows = [(k, v) for k, v in data.values.items()]
        shown = ", ".join(f"{phrases.say(k, s.language)} {phrases.document_value(k, v, s.language)}" for k, v in rows)
        spoken = ", ".join(f"{phrases.say(k, voice)} {phrases.document_value(k, v, voice, spoken=True)}" for k, v in rows)
        p.icon, p.title = doc.icon, phrases.pick(doc.label, s.language)
        p.sections = [ReviewSection(title=p.title, rows=[
            ReviewRow(id=k, label=phrases.say(k, s.language), value=phrases.document_value(k, v, s.language)) for k, v in rows])]
        p.say(s, "confirm_document", item=doc.label, value=shown, spoken={"value": spoken}).choices(s, YES, NO)

    def choose(self, s, option):
        if option == "no":
            s.pending_document = None
            s.goto("ask_document", s.arg, remember=False)
            return
        s.application.documents[s.arg] = s.pending_document.model_copy(update={"confirmed": True})
        s.pending_document = None
        self.engine.done(s, f"doc:{s.arg}")


class Mismatch(Step):
    remember = False

    def prompt(self, s, p):
        item = self.engine.open_mismatches(s)[0]
        field, doc = s.scheme.field(item.field), s.scheme.document(item.document)
        texts = [{"shown": phrases.field_value(field, item.in_document, s.language, x),
                  "spoken": phrases.field_value(field, item.spoken, s.language, x)} for x in (False, True)]
        voice, values = phrases.voice(s.language), {"document": doc.label, "item": field.label}
        p.icon, p.title = "compare_arrows", phrases.pick(field.label, s.language)
        p.add(phrases.say("mismatch", s.language, **values, **texts[0]), phrases.say("mismatch", voice, **values, **texts[1]), voice)
        p.options = [
            Option(id="document", icon=doc.icon, label=phrases.say("document", s.language, value=texts[0]["shown"])),
            Option(id="spoken", icon="mic", label=phrases.say("spoken", s.language, value=texts[0]["spoken"])),
        ]

    def match(self, s, text):
        item = self.engine.open_mismatches(s)[0]
        field, doc = s.scheme.field(item.field), s.scheme.document(item.document)
        if field.type != FieldType.NAME:
            value = parse(field, text).value
            if value in (item.spoken, item.in_document):
                return "document" if value == item.in_document else "spoken"
        if contains(text, ["kagaz", "document", "card", "paper", "कागज़", "कार्ड", "डॉक्यूमेंट", *doc.aliases, *doc.label.values()]):
            return "document"
        if contains(text, ["maine", "mera", "bataya", "bola", "said", "i said", "mine", "मैंने", "मेरा", "बताया", "बोला"]):
            return "spoken"
        return None

    def choose(self, s, option):
        item = self.engine.open_mismatches(s)[0]
        s.application.discrepancies.append(item.model_copy(update={"chosen": option}))
        if option == "document":
            s.application.values[item.field] = item.in_document
        self.engine.store.audit("mismatch_resolved", "citizen", session=s.id, field=item.field, document=item.document, chosen=option)
        self.engine.advance(s)


class Eligibility(Step):
    remember = False

    def prompt(self, s, p):
        p.icon = "rule"
        shown, spoken = (" ".join(phrases.pick(f.message, x) for f in s.findings) for x in (s.language, phrases.voice(s.language)))
        p.say(s, "problems", value=shown, spoken={"value": spoken})
        p.choices(s, ("fix", "fix", "build", "positive"), ("continue", "continue", "arrow_forward", "neutral"))

    def match(self, s, text):
        if contains(text, ["aage", "continue", "skip", "आगे", "ऐसे ही", "aise hi"]):
            return "continue"
        if contains(text, ["theek", "thik", "fix", "ठीक", "सुधार", "sudhaar", "abhi", "अभी"]) and not intents.is_no(text):
            return "fix"
        return {"yes": "fix", "no": "continue"}.get(super().match(s, text))

    def choose(self, s, option):
        if option == "fix":
            s.queue = list(dict.fromkeys(f.target for f in s.findings))
        else:
            s.accepted = frozenset(f.rule_id for f in s.findings)
        self.engine.advance(s)


class Review(Step):
    def prompt(self, s, p):
        sections = form_sections(s)
        section = sections[int(s.arg)]
        voice = phrases.voice(s.language)
        spoken = form_sections(s, voice, spoken=True)[int(s.arg)]
        p.icon, p.title, p.sections = "fact_check", section.title, [section]
        text = [", ".join(f"{r.label} {r.value}" for r in x.rows) for x in (section, spoken)]
        before = p.display
        p.say(s, "review", section=section.title, value=text[0], spoken={"section": spoken.title, "value": text[1]}).choices(s, YES, NO)
        # The card shows the rows, so the sentence does not repeat them.
        p.display = f'{before} {phrases.say("review_shown", s.language, section=section.title)}'.strip()

    def choose(self, s, option):
        following = int(s.arg) + 1
        if option == "no":
            s.goto("change")
        elif following < len(form_sections(s)):
            s.goto("review", str(following))
        else:
            s.goto("submit")


class Change(Step):
    remember = False

    def prompt(self, s, p):
        p.icon, p.tap_open = "edit", True
        p.say(s, "ask_change")
        p.options = [Option(id=f"field:{f.id}", label=phrases.pick(f.label, s.language), icon=f.icon) for f in s.scheme.fields]
        p.options += [Option(id=f"doc:{d.id}", label=phrases.pick(d.label, s.language), icon=d.icon) for d in s.scheme.documents]

    def match(self, s, text):
        return intents.target_in(text, s.scheme)

    def choose(self, s, option):
        self.engine.open_target(s, option)


class Submit(Step):
    def prompt(self, s, p):
        p.icon, p.sections = "send", form_sections(s)
        p.say(s, "submit").choices(s, ("submit", "submit_button", "send", "positive"), NO)

    def match(self, s, text):
        if intents.is_submit(text):
            return "submit"
        return "no" if intents.is_no(text) else None

    def choose(self, s, option):
        if option == "no":
            s.goto("change")
        else:
            s.otp = f"{secrets.randbelow(9000) + 1000}"
            s.goto("otp")


class Otp(Step):
    remember = False

    def prompt(self, s, p):
        p.icon, p.demo_code = "sms", s.otp
        p.tap, p.tap_open = TapInput(type="number"), s.failures >= 2
        p.say(s, "otp")

    def answer(self, s, text):
        digits = s.partial + parse_digits(text)
        if digits == s.otp:
            self.engine.submit(s)
        elif 0 < len(digits) < 4 and digits != s.partial:
            s.partial = digits
        else:
            s.partial = ""
            # A new code after each wrong try, so it cannot be guessed by repetition.
            if digits:
                s.otp = f"{secrets.randbelow(9000) + 1000}"
            s.fail("otp_wrong" if digits else "unclear")


class Submitted(Step):
    remember = False

    def prompt(self, s, p):
        p.icon, p.value = "task_alt", s.application.reference
        p.say(s, "submitted", value=s.application.reference, spoken={"value": " ".join(s.application.reference.replace("-", " "))})
        p.choices(s, ("refresh", "refresh", "hearing", "positive"))

    def match(self, s, text):
        return "refresh" if contains(text, ["status", "result", "natija", "स्टेटस", "स्थिति", "नतीजा"]) or intents.is_yes(text) else None

    def choose(self, s, option):
        s.history.clear()
        s.goto("status", remember=False)


class Status(Step):
    remember = False

    def prompt(self, s, p):
        application = self.engine.store.latest_for(s.citizen_id)
        reason = application.decisions[-1].reason if application.decisions else {}
        p.status, p.value = application.status, application.reference
        p.icon = {"approved": "verified", "rejected": "cancel", "correction": "build"}.get(application.status, "hourglass_top")
        texts = [phrases.pick(reason, x) if reason else "" for x in (s.language, phrases.voice(s.language))]
        p.say(s, f"status_{application.status}", name=application.scheme_name, value=texts[0], spoken={"value": texts[1]})
        if application.status == "correction":
            p.choices(s, ("fix", "fix", "build", "positive"))
        elif application.status != "submitted":
            p.choices(s, ("new", "new", "add", "neutral"))
        p.choices(s, ("refresh", "refresh", "hearing", "neutral"))

    def match(self, s, text):
        if contains(text, ["status", "result", "स्टेटस", "स्थिति", "नतीजा"]):
            return "refresh"
        if contains(text, ["naya", "new", "नया"]):
            return "new"
        wants_fix = intents.is_yes(text) or contains(text, ["fix", "theek karo", "theek karein", "ठीक करो", "ठीक करें", "sudhaar", "सुधार"])
        return "fix" if wants_fix and not intents.is_no(text) else None

    def choose(self, s, option):
        if option == "fix":
            self.engine.start_correction(s)
        elif option == "new":
            s.application = s.scheme = None
            s.goto("scheme", remember=False)


STEPS: dict[str, type[Step]] = {
    "language": Language, "scheme": ChooseScheme, "confirm_scheme": ConfirmScheme, "ask_field": AskField,
    "confirm_field": ConfirmField, "ask_document": AskDocument, "consent": Consent, "upload": Upload, "camera": Camera,
    "confirm_document": ConfirmDocument, "mismatch": Mismatch, "eligibility": Eligibility, "review": Review, "change": Change,
    "submit": Submit, "otp": Otp, "submitted": Submitted, "status": Status,
}


def form_sections(s: Session, lang: str = "", spoken: bool = False) -> list[ReviewSection]:
    lang = lang or s.language
    sections = []
    for name in dict.fromkeys(f.section for f in s.scheme.fields):
        rows = [ReviewRow(id=f"field:{f.id}", label=phrases.pick(f.label, lang),
                          value=phrases.field_value(f, s.application.values[f.id], lang, spoken))
                for f in s.scheme.fields if f.section == name and f.id in s.application.values]
        title = phrases.say(name, lang) if name in phrases.CATALOG else name
        sections.append(ReviewSection(title=title, rows=rows))
    if s.scheme.documents:
        rows = [ReviewRow(id=f"doc:{d.id}", label=phrases.pick(d.label, lang), value=phrases.say("attached", lang))
                for d in s.scheme.documents if d.id in s.application.documents]
        sections.append(ReviewSection(title=phrases.say("documents", lang), rows=rows))
    return sections


def unresolved(s: Session) -> list[Discrepancy]:
    """Differences between answers and papers the citizen has not settled yet."""
    app = s.application
    settled = {(d.field, d.document, d.spoken, d.in_document) for d in app.discrepancies}
    found = [m for d in app.documents for m in find_mismatches(s.scheme, app, d)]
    return [m for m in found if (m.field, m.document, m.spoken, m.in_document) not in settled
            and s.scheme.field(m.field) and validate(s.scheme.field(m.field), m.in_document)]


def current_findings(s: Session) -> list:
    """Drop settled differences that later answers made irrelevant, then run the rules."""
    app = s.application
    live = {(m.field, m.document, m.spoken, m.in_document) for d in app.documents for m in find_mismatches(s.scheme, app, d)}
    app.discrepancies = [d for d in app.discrepancies
                         if d.chosen == "document" or (d.field, d.document, d.spoken, d.in_document) in live]
    return rules.evaluate(s.scheme, app)


def _tap_input(field: FieldSpec, lang: str) -> TapInput:
    match field.type:
        case FieldType.CHOICE:
            return TapInput(type="choices", options=[Option(id=c.value, label=phrases.pick(c.label, lang)) for c in field.choices])
        case FieldType.DISTRICT:
            names = places.names()
            ordered = [*places.COMMON, *(n for n in names if n not in places.COMMON)]
            return TapInput(type="choices", options=[
                Option(id=n, label=n if lang == "en" else names[n], icon="location_on") for n in ordered])
        case FieldType.AGE | FieldType.MONEY | FieldType.DIGITS:
            return TapInput(type="number")
        case FieldType.IFSC:
            return TapInput(type="code")
    return TapInput(type="text")
