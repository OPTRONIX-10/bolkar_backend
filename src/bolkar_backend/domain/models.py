"""Typed data shared by every layer. A published `Scheme` drives the whole app."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

LocalText = dict[str, str]
"""Text per language: `hi` (Devanagari), `en`, `hinglish` (Roman Hindi)."""


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid4().hex


class FieldType(StrEnum):
    NAME = "name"
    AGE = "age"
    CHOICE = "choice"
    DISTRICT = "district"
    MONEY = "money"
    DIGITS = "digits"
    IFSC = "ifsc"
    TEXT = "text"


class Choice(BaseModel):
    value: str
    label: LocalText
    aliases: list[str] = []


class FieldSpec(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    type: FieldType
    label: LocalText
    question: LocalText = {}
    icon: str = "edit"
    section: str = "personal"
    aliases: list[str] = []
    min_digits: int | None = Field(default=None, ge=1, le=20)
    max_digits: int | None = Field(default=None, ge=1, le=20)
    choices: list[Choice] = []


class DocumentSpec(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    label: LocalText
    icon: str = "description"
    aliases: list[str] = []
    cross_checks: dict[str, str] = {}
    """Application field id -> key extracted from this document."""


class RuleOp(StrEnum):
    GTE = "gte"
    LTE = "lte"
    GT = "gt"
    LT = "lt"
    EQ = "eq"
    IN_STATE = "in_state"
    MAX_AGE_DAYS = "max_age_days"


class Severity(StrEnum):
    NOT_ELIGIBLE = "not_eligible"
    NEEDS_CORRECTION = "needs_correction"


class Rule(BaseModel):
    id: str
    label: str
    fact: str
    """Field id, or `doc.<document id>.<extracted key>`."""
    op: RuleOp
    value: str | int | float
    severity: Severity
    source_document: str
    message: LocalText = {}


class Scheme(BaseModel):
    id: str = Field(default_factory=new_id)
    name: LocalText
    aliases: list[str] = []
    icon: str = "account_balance"
    state: str = "Uttar Pradesh"
    fields: list[FieldSpec]
    documents: list[DocumentSpec]
    rules: list[Rule]
    status: str = "draft"
    extracted_by: str = "manual"
    updated_at: datetime = Field(default_factory=now)

    def field(self, field_id: str) -> FieldSpec | None:
        return next((f for f in self.fields if f.id == field_id), None)

    def document(self, doc_id: str) -> DocumentSpec | None:
        return next((d for d in self.documents if d.id == doc_id), None)


class DocumentData(BaseModel):
    """Values read from a document. The image itself is never persisted."""

    type: str
    source: str
    values: dict[str, Any]
    extracted_by: str
    confirmed: bool = False


class Finding(BaseModel):
    """One failed deterministic check."""

    rule_id: str
    label: str
    severity: Severity
    source_document: str
    target: str
    """What the citizen can fix: `field:age` or `doc:income_certificate`."""
    actual: Any = None
    message: LocalText


class Bucket(StrEnum):
    ELIGIBLE = "eligible"
    NEEDS_CORRECTION = "needs_correction"
    NOT_ELIGIBLE = "not_eligible"


class Discrepancy(BaseModel):
    field: str
    document: str
    spoken: Any
    in_document: Any
    chosen: str = ""


class Decision(BaseModel):
    action: str
    reason: LocalText
    targets: list[str] = []
    at: datetime = Field(default_factory=now)


class Application(BaseModel):
    id: str = Field(default_factory=new_id)
    reference: str = ""
    citizen_id: str
    scheme_id: str
    scheme_name: LocalText = {}
    language: str = "hi"
    values: dict[str, Any] = {}
    documents: dict[str, DocumentData] = {}
    discrepancies: list[Discrepancy] = []
    findings: list[Finding] = []
    bucket: Bucket = Bucket.ELIGIBLE
    status: str = "draft"
    version: int = 0
    decisions: list[Decision] = []
    submitted_at: datetime = Field(default_factory=now)
