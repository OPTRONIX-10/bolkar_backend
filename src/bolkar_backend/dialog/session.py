"""One citizen's conversation, and the prompt sent to the app after each turn."""

import time
from dataclasses import dataclass, field
from threading import RLock
from typing import Any

from pydantic import BaseModel

from ..domain.models import Application, DocumentData, Finding, Scheme, new_id
from ..language import phrases


class Speech(BaseModel):
    text: str
    lang: str


class Option(BaseModel):
    id: str
    label: str
    icon: str = "check"
    tone: str = "neutral"


class TapInput(BaseModel):
    type: str
    """`choices`, `number`, `code` or `text`."""
    options: list[Option] = []


class ReviewRow(BaseModel):
    id: str
    label: str
    value: str


class ReviewSection(BaseModel):
    title: str
    rows: list[ReviewRow]


class Prompt(BaseModel):
    """Everything the app needs to show and speak one screen."""

    session_id: str = ""
    step: str = ""
    language: str = ""
    display: str = ""
    speech: list[Speech] = []
    icon: str = "mic"
    options: list[Option] = []
    input: str = "voice"
    """`voice`, `upload` or `camera`."""
    tap: TapInput | None = None
    tap_open: bool = False
    title: str = ""
    value: str = ""
    sections: list[ReviewSection] = []
    demo_code: str = ""
    progress: float = 0
    can_go_back: bool = False
    status: str = ""

    def say(self, session: "Session", key: str, spoken: dict[str, Any] | None = None, **values: Any) -> "Prompt":
        """Append a catalogue sentence, shown and spoken. `spoken` overrides values for the voice."""
        voice = phrases.voice(session.language)
        return self.add(phrases.say(key, session.language, **values), phrases.say(key, voice, **(values | (spoken or {}))), voice)

    def add(self, display: str, speech: str, lang: str) -> "Prompt":
        self.display = f"{self.display} {display}".strip()
        self.speech.append(Speech(text=speech, lang=lang))
        return self

    def choices(self, session: "Session", *items: tuple[str, str, str, str]) -> "Prompt":
        """Add buttons given as (option id, phrase key, icon, tone)."""
        self.options += [Option(id=i, label=phrases.say(key, session.language), icon=icon, tone=tone) for i, key, icon, tone in items]
        return self


@dataclass
class Session:
    citizen_id: str
    id: str = field(default_factory=new_id)
    language: str = "hi"
    step: str = "language"
    arg: str = ""
    history: list[tuple[str, str]] = field(default_factory=list)
    scheme: Scheme | None = None
    application: Application | None = None
    resubmitting: tuple[str, int] | None = None
    draft: Any = None
    partial: str = ""
    failures: int = 0
    pending_document: DocumentData | None = None
    queue: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    accepted: frozenset[str] = frozenset()
    otp: str = ""
    notices: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    touched: float = field(default_factory=time.monotonic)
    lock: Any = field(default_factory=RLock, repr=False)

    def notify(self, key: str, **values: Any) -> None:
        self.notices.append((key, values))

    def goto(self, step: str, arg: str = "", remember: bool = True) -> None:
        if remember and (not self.history or self.history[-1] != (self.step, self.arg)):
            self.history.append((self.step, self.arg))
        self.step, self.arg = step, arg
        self.failures, self.partial = 0, ""

    def fail(self, key: str, **values: Any) -> None:
        self.failures += 1
        self.notify(key, **values)
        if self.failures == 2:
            self.notify("use_taps")
