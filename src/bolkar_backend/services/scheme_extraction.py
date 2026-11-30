"""Turn an uploaded form and eligibility PDF into a draft scheme for an official to review."""

import io
import re

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from ..domain.models import Choice, DocumentSpec, FieldSpec, LocalText, Rule, Scheme
from .claude import Claude, DraftScheme
from .seed import load_demo_scheme


class ExtractionError(Exception):
    pass


def extract(claude: Claude, form: bytes, eligibility: bytes) -> Scheme:
    draft = claude.extract_scheme(form, eligibility)
    return _from_claude(draft, claude.model) if draft else _from_keywords(_text(form), _text(eligibility))


def _text(pdf: bytes) -> str:
    try:
        text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)
    except (PyPdfError, ValueError, KeyError) as error:
        raise ExtractionError("This PDF could not be opened.") from error
    if not text.strip():
        raise ExtractionError("This PDF is a scan without text. Configure an AI key to read it.")
    return text


def _from_claude(draft: DraftScheme, model: str) -> Scheme:
    known = load_demo_scheme()
    fields = []
    for f in draft.fields:
        template = known.field(f.id)
        fields.append(template if template and template.type == f.type else FieldSpec(
            id=f.id, type=f.type, label=f.label.model_dump(), question=f.question.model_dump(), section=f.section,
            aliases=f.aliases, min_digits=f.digits, max_digits=f.digits,
            choices=[Choice(value=c, label={"en": c}) for c in f.choices]))
    documents = [known.document(d.id) or DocumentSpec(id=d.id, label=d.label.model_dump(), aliases=d.aliases)
                 for d in draft.documents]
    rules = [Rule(id=r.id, label=r.label, fact=r.fact, op=r.op, value=_number_or_text(r.value), severity=r.severity,
                  source_document=r.source_document, message=r.message.model_dump()) for r in draft.rules]
    return Scheme(name=draft.name.model_dump(), aliases=draft.aliases, state=draft.state, fields=fields, documents=documents,
                  rules=rules, extracted_by=model)


_FIELD_WORDS = {
    "full_name": r"\bname\b|नाम", "age": r"\bage\b|आयु|उम्र", "gender": r"\bgender\b|\bsex\b|लिंग", "aadhaar": r"aadh?aar|आधार",
    "district": r"\bdistrict\b|जिला|ज़िला", "income": r"\bincome\b|आय\b", "bank_account": r"account\s*(no|number)|bank account|खाता",
    "ifsc": r"\bifsc\b",
}
_DOCUMENT_WORDS = {
    "aadhaar_card": r"aadh?aar\s*card|आधार कार्ड", "income_certificate": r"income\s*certificate|आय प्रमाण",
    "bank_passbook": r"pass\s?book|पासबुक",
}


def _from_keywords(form: str, eligibility: str) -> Scheme:
    """Offline fallback: recognises the common pension-form vocabulary."""
    known = load_demo_scheme()
    both = f"{form}\n{eligibility}"
    fields = [f for f in known.fields if re.search(_FIELD_WORDS[f.id], form, re.I)]
    documents = [d for d in known.documents if re.search(_DOCUMENT_WORDS[d.id], both, re.I)]
    if not fields:
        raise ExtractionError("No known form fields were found in this PDF.")
    title = next((line.strip() for line in form.splitlines() if line.strip()), "New scheme")[:80]
    name: LocalText = {"hi": title, "en": title, "hinglish": title}
    rules = _keyword_rules(eligibility, known, {f.id for f in fields}, {d.id for d in documents})
    return Scheme(name=name, aliases=[title], state=known.state, fields=fields, documents=documents, rules=rules,
                  extracted_by="keyword-rules")


def _keyword_rules(text: str, known: Scheme, fields: set[str], documents: set[str]) -> list[Rule]:
    flat = " ".join(text.split())
    rules = {r.id: r for r in known.rules}
    found = []
    age = re.search(r"\bage\b[^.]{0,40}?(\d{2})\s*(?:years)?\s*(?:or|and)\s*(?:above|more|older)", flat, re.I)
    if age and "age" in fields:
        found.append(_rule(rules["age_minimum"], f"Age {age[1]} or above", int(age[1])))
    income = re.search(r"income[^.]{0,40}?(?:below|less than|under)\s*(?:rs\.?|₹|inr)?\s*([\d,.]+)\s*(lakh)?", flat, re.I)
    if income and "income" in fields:
        amount = round(float(income[1].rstrip(".").replace(",", "")) * (100_000 if income[2] else 1))
        found.append(_rule(rules["income_limit"], f"Annual income below ₹{amount}", amount))
        if "income_certificate" in documents:
            found.append(_rule(rules["certificate_income_limit"], f"Certificate income below ₹{amount}", amount))
    if re.search(r"resident of", flat, re.I) and "district" in fields:
        found.append(rules["state_resident"])
    if re.search(r"income certificate[^.]{0,60}?(one year|1 year|12 months)", flat, re.I) and "income_certificate" in documents:
        found.append(rules["income_certificate_valid"])
    return found


def _rule(template: Rule, label: str, value: int) -> Rule:
    """The spoken message names the limit, so reuse it only when the limit is unchanged."""
    message = template.message if template.value == value else {}
    return template.model_copy(update={"label": label, "value": value, "message": message})


def _number_or_text(value: str) -> int | float | str:
    plain = value.replace(",", "")
    if re.fullmatch(r"\d+", plain):
        return int(plain)
    return float(plain) if re.fullmatch(r"\d+\.\d+", plain) else value
