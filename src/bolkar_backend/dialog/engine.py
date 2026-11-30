"""Runs the conversation: global voice commands, navigation, documents and submission."""

import secrets
import time
from threading import RLock

from ..domain import rules
from ..domain.models import DocumentData, FieldSpec, now
from ..domain.validators import validate
from ..language import intents
from ..services.claude import Claude
from ..services.documents import DocumentReader, UnreadableImage, check_frame, digilocker
from ..services.store import Store
from .session import Option, Prompt, Session
from .steps import STEPS, Step, current_findings, unresolved

SESSION_SECONDS = 30 * 60
MIN_CONFIDENCE = 0.5
_FORM_STEPS = {"ask_field", "confirm_field", "ask_document", "consent", "upload", "camera", "confirm_document", "mismatch",
               "eligibility", "review", "change", "submit"}


class Engine:
    def __init__(self, store: Store, claude: Claude, reader: DocumentReader):
        self.store = store
        self._claude = claude
        self._reader = reader
        self._steps: dict[str, Step] = {name: step(self) for name, step in STEPS.items()}
        self._sessions: dict[str, Session] = {}
        self._lock = RLock()

    # Sessions

    def start(self, citizen_id: str) -> Prompt:
        session = Session(citizen_id=citizen_id)
        existing = self.store.latest_for(citizen_id)
        if existing:
            session.language, session.step = existing.language, "status"
        with self._lock:
            self._drop_expired()
            self._sessions[session.id] = session
        return self.render(session)

    def session(self, session_id: str) -> Session | None:
        with self._lock:
            self._drop_expired()
            session = self._sessions.get(session_id)
            if session:
                session.touched = time.monotonic()
            return session

    def end(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def _drop_expired(self) -> None:
        limit = time.monotonic() - SESSION_SECONDS
        self._sessions = {i: s for i, s in self._sessions.items() if s.touched > limit}

    # Turns

    def reply(self, s: Session, text: str = "", option: str = "", confidence: float | None = None, noisy: bool = False,
              tapped: bool = False) -> Prompt:
        with s.lock:
            step = self._steps[s.step]
            if option:
                self._choose(s, step, option)
            elif tapped and text.strip():
                step.answer(s, text)
            elif noisy or not text.strip() or (confidence is not None and confidence < MIN_CONFIDENCE):
                s.fail("unclear")
            else:
                self._hear(s, step, text)
            return self.render(s)

    def _choose(self, s: Session, step: Step, option: str) -> None:
        if option == "back":
            self._back(s)
        elif option in {o.id for o in self.prompt_options(s)}:
            step.choose(s, option)

    def _hear(self, s: Session, step: Step, text: str) -> None:
        if intents.is_repeat(text):
            return
        if intents.is_back(text):
            self._back(s)
        elif intents.wants_language_change(text):
            s.goto("language", remember=step.remember)
        elif s.step in _FORM_STEPS and (target := intents.correction_target(text, s.scheme)):
            self.open_target(s, target)
        else:
            step.answer(s, text)

    def _back(self, s: Session) -> None:
        if s.step == "submitted":
            return
        if s.history:
            s.step, s.arg = s.history.pop()
            s.failures, s.partial = 0, ""

    def prompt_options(self, s: Session) -> list[Option]:
        prompt = Prompt()
        self._steps[s.step].prompt(s, prompt)
        return prompt.options

    def render(self, s: Session) -> Prompt:
        prompt = Prompt(session_id=s.id, step=s.step, language=s.language)
        for key, values in s.notices:
            prompt.say(s, key, **values)
        s.notices.clear()
        self._steps[s.step].prompt(s, prompt)
        prompt.progress = self._progress(s)
        prompt.can_go_back = bool(s.history) and s.step not in ("submitted", "status", "language")
        return prompt

    def _progress(self, s: Session) -> float:
        if not s.scheme or not s.application or s.step in ("status", "scheme", "language"):
            return 0
        if s.step in ("submitted", "otp", "submit"):
            return 1
        done = sum(f.id in s.application.values for f in s.scheme.fields) + sum(d.id in s.application.documents for d in s.scheme.documents)
        return done / (len(s.scheme.fields) + len(s.scheme.documents) + 1)

    # Navigation used by steps

    def advance(self, s: Session) -> None:
        """Go to the next thing the form still needs."""
        app, scheme = s.application, s.scheme
        remember = self._steps[s.step].remember
        missing_field = next((f.id for f in scheme.fields if f.id not in app.values), None)
        missing_doc = next((d.id for d in scheme.documents if d.id not in app.documents), None)
        if s.queue:
            self.open_target(s, s.queue[0])
        elif missing_field:
            s.goto("ask_field", missing_field, remember)
        elif missing_doc:
            s.goto("ask_document", missing_doc, remember)
        elif unresolved(s):
            s.goto("mismatch", remember=remember)
        else:
            s.findings = current_findings(s)
            if {f.rule_id for f in s.findings} - s.accepted:
                s.goto("eligibility", remember=remember)
                return
            if not s.findings:
                s.notify("eligible")
            s.goto("review", "0", remember)

    def done(self, s: Session, target: str) -> None:
        s.queue = [t for t in s.queue if t != target]
        self.advance(s)

    def open_target(self, s: Session, target: str) -> None:
        kind, _, key = target.partition(":")
        if target == "language":
            s.goto("language", remember=False)
        else:
            s.goto("ask_field" if kind == "field" else "ask_document", key, self._steps[s.step].remember)

    def open_mismatches(self, s: Session):
        return unresolved(s)

    # Answers and documents

    def interpret(self, field: FieldSpec, text: str):
        """LLM fallback for messy answers; the result must pass the same validators."""
        if not self._claude.enabled:
            return None
        value = self._claude.interpret(field, text)
        valid = value is not None and validate(field, value)
        self.store.audit("answer_interpreted", self._claude.model, field=field.id, heard=text, value=value, accepted=valid)
        return value if valid else None

    def fetch_digilocker(self, s: Session) -> None:
        self._received(s, digilocker(s.scheme.document(s.arg)))

    def receive_document(self, s: Session, image: bytes) -> Prompt:
        with s.lock:
            if s.step not in ("upload", "camera"):
                return self.render(s)
            spec = s.scheme.document(s.arg)
            try:
                data = self._reader.read(spec, image, s.step)
            except UnreadableImage:
                data = None
            if data:
                self._received(s, data)
            else:
                self.store.audit("document_unreadable", "reader", session=s.id, document=s.arg)
                s.notify("document_unreadable")
                s.goto("ask_document", s.arg, remember=False)
            return self.render(s)

    def _received(self, s: Session, data: DocumentData) -> None:
        self.store.audit("document_extracted", data.extracted_by, session=s.id, document=s.arg, source=data.source, values=data.values)
        s.pending_document = data
        s.goto("confirm_document", s.arg, remember=False)

    def guide_camera(self, s: Session, image: bytes) -> Prompt:
        prompt = Prompt(session_id=s.id, step=s.step, language=s.language)
        try:
            key = check_frame(image)
        except UnreadableImage:
            key = "frame_blur"
        prompt.status = key
        return prompt.say(s, key)

    # Submission and correction

    def submit(self, s: Session) -> None:
        app = s.application
        app.findings = current_findings(s)
        app.bucket = rules.bucket_for(app.findings)
        app.reference = app.reference or f"BK-{secrets.randbelow(90000) + 10000}"
        app.status, app.language, app.submitted_at = "submitted", s.language, now()
        app.version += 1
        s.history.clear()
        s.otp = ""
        if not self.store.save_application(app, s.resubmitting):
            # The official acted in the meantime: tell the citizen the current state instead.
            s.goto("status", remember=False)
            return
        self.store.audit("application_submitted", "rules-engine", application=app.id, version=app.version, bucket=app.bucket,
                         failed_rules=[f.rule_id for f in app.findings])
        s.goto("submitted", remember=False)

    def start_correction(self, s: Session) -> None:
        stored = self.store.latest_for(s.citizen_id)
        scheme = stored and self.store.scheme(stored.scheme_id)
        if not scheme or stored.status != "correction":
            return
        s.application, s.scheme = stored, scheme
        s.resubmitting = (stored.status, stored.version)
        s.queue, s.accepted = list(stored.decisions[-1].targets), frozenset()
        s.history.clear()
        self.advance(s)
