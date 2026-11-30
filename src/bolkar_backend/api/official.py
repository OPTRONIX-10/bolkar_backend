"""Endpoints used by the officials' dashboard."""

import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from ..domain.models import Application, Decision, LocalText, Scheme, new_id
from ..domain.rules import publish_problems
from ..language import phrases
from ..services import scheme_extraction
from ..services.claude import Claude
from ..services.seed import seed
from ..services.store import Store
from .citizen import read_upload


def require_official(request: Request, x_official_code: Annotated[str, Header()] = "") -> None:
    expected = request.app.state.settings.official_code
    if not secrets.compare_digest(x_official_code.encode(), expected.encode()):
        raise HTTPException(401, "Wrong access code")


router = APIRouter(prefix="/api/official", tags=["official"], dependencies=[Depends(require_official)])


class DecisionRequest(BaseModel):
    action: Literal["approve", "reject", "correction"]
    version: int
    """The version the official reviewed; a newer one is never decided by mistake."""
    findings: list[str] = []
    """Failed rules to include in the spoken reason."""
    targets: list[str] = []
    note: str = Field(default="", max_length=500)


def get_store(request: Request) -> Store:
    return request.app.state.store


def get_claude(request: Request) -> Claude:
    return request.app.state.claude


StoreDep = Annotated[Store, Depends(get_store)]
ClaudeDep = Annotated[Claude, Depends(get_claude)]


@router.get("/session", status_code=204)
def check_access() -> None:
    """Succeeds only with a valid access code."""


@router.get("/applications")
def applications(store: StoreDep) -> list[Application]:
    return store.applications()


@router.post("/applications/{application_id}/decision")
def decide(application_id: str, body: DecisionRequest, store: StoreDep, claude: ClaudeDep) -> Application:
    application = store.application(application_id)
    if application is None:
        raise HTTPException(404, "Application not found")
    if (application.status, application.version) != ("submitted", body.version):
        raise _changed()
    scheme = store.scheme(application.scheme_id)
    allowed = {f"field:{f.id}" for f in scheme.fields} | {f"doc:{d.id}" for d in scheme.documents}
    chosen = [f for f in application.findings if f.rule_id in body.findings]
    if body.action != "approve" and not (chosen or body.note.strip()):
        raise HTTPException(422, "Give a reason: choose a failed rule or write a note")
    if body.action == "correction" and (not body.targets or not set(body.targets) <= allowed):
        raise HTTPException(422, "Choose what the citizen must correct")
    reason = _join([f.message for f in chosen] + ([_localise(body.note.strip(), claude, store)] if body.note.strip() else []))
    application.decisions.append(Decision(action=body.action, reason=reason, targets=body.targets if body.action == "correction" else []))
    application.status = {"approve": "approved", "reject": "rejected", "correction": "correction"}[body.action]
    if not store.save_application(application, expect=("submitted", body.version)):
        raise _changed()
    store.audit("official_decision", "official", application=application.id, version=body.version, action=body.action, reason=reason)
    return application


def _changed() -> HTTPException:
    return HTTPException(409, "This application has changed. Reload and review it again.")


def _join(parts: list[LocalText]) -> LocalText:
    return {lang: " ".join(phrases.pick(p, lang) for p in parts) for lang in phrases.LANGUAGES} if parts else {}


def _localise(note: str, claude: Claude, store: Store) -> LocalText:
    translated = claude.translate(note)
    if translated:
        store.audit("note_translated", claude.model, note=note, output=translated)
    return translated or {lang: note for lang in phrases.LANGUAGES}


@router.get("/schemes")
def schemes(store: StoreDep) -> list[Scheme]:
    return store.schemes()


@router.post("/schemes/extract", status_code=201)
def extract_scheme(form: UploadFile, eligibility: UploadFile, store: StoreDep, claude: ClaudeDep) -> Scheme:
    """Read both PDFs into a draft. Nothing reaches citizens until it is published."""
    try:
        scheme = scheme_extraction.extract(claude, read_upload(form), read_upload(eligibility))
    except scheme_extraction.ExtractionError as error:
        raise HTTPException(422, str(error)) from error
    scheme.id, scheme.status = new_id(), "draft"
    store.save_scheme(scheme)
    store.audit("scheme_extracted", scheme.extracted_by, scheme=scheme.model_dump(mode="json"))
    return scheme


@router.put("/schemes/{scheme_id}")
def update_scheme(scheme_id: str, body: Scheme, store: StoreDep) -> Scheme:
    """Save edits. An edited scheme returns to draft and must be reviewed again."""
    current = _find(store, scheme_id)
    body.id, body.status, body.extracted_by = scheme_id, "draft", current.extracted_by
    store.save_scheme(body)
    store.audit("scheme_edited", "official", scheme=body.model_dump(mode="json"))
    return body


@router.post("/schemes/{scheme_id}/publish")
def publish_scheme(scheme_id: str, store: StoreDep) -> Scheme:
    scheme = _find(store, scheme_id)
    problems = publish_problems(scheme)
    if problems:
        raise HTTPException(422, " ".join(problems))
    scheme.status = "published"
    store.save_scheme(scheme)
    store.audit("scheme_published", "official", scheme_id=scheme_id)
    return scheme


def _find(store: Store, scheme_id: str) -> Scheme:
    scheme = store.scheme(scheme_id)
    if scheme is None:
        raise HTTPException(404, "Scheme not found")
    return scheme


@router.get("/audit")
def audit(store: StoreDep) -> list[dict[str, Any]]:
    return store.audit_entries()


@router.post("/demo/reset", status_code=204)
def reset_demo(store: StoreDep) -> None:
    """Put the seeded application back to its first state, so the demo can be repeated."""
    seed(store, reset=True)
    store.audit("demo_reset", "official")
