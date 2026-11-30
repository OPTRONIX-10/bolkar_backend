"""Endpoints used by the citizen app."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from ..dialog.engine import Engine
from ..dialog.session import Prompt, Session
from ..services.speech import SpeechToText

router = APIRouter(prefix="/api", tags=["citizen"])
MAX_UPLOAD = 10 * 1024 * 1024


class StartSession(BaseModel):
    citizen_id: str = Field(min_length=8, max_length=64)


class Reply(BaseModel):
    """What the citizen said (`text`) or the button they pressed (`option`)."""

    text: str = Field(default="", max_length=500)
    option: str = Field(default="", max_length=64)
    confidence: float | None = None
    noisy: bool = False
    tapped: bool = False


class Transcript(BaseModel):
    text: str
    noisy: bool
    confidence: float | None


class AppConfig(BaseModel):
    speech: str
    """`server` to record and upload audio, `device` to use the phone's recogniser."""


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def get_speech(request: Request) -> SpeechToText:
    return request.app.state.speech


def get_session(session_id: str, engine: Annotated[Engine, Depends(get_engine)]) -> Session:
    session = engine.session(session_id)
    if session is None:
        raise HTTPException(404, "Session expired")
    return session


EngineDep = Annotated[Engine, Depends(get_engine)]
SessionDep = Annotated[Session, Depends(get_session)]
SpeechDep = Annotated[SpeechToText, Depends(get_speech)]


def read_upload(file: UploadFile) -> bytes:
    data = file.file.read(MAX_UPLOAD + 1)
    if not data or len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File must be between 1 byte and 10 MB")
    return data


@router.get("/config")
def config(speech: SpeechDep) -> AppConfig:
    return AppConfig(speech="server" if speech.enabled else "device")


@router.post("/sessions", status_code=201)
def start_session(body: StartSession, engine: EngineDep) -> Prompt:
    return engine.start(body.citizen_id)


@router.get("/sessions/{session_id}")
def current_prompt(session: SessionDep, engine: EngineDep) -> Prompt:
    with session.lock:
        return engine.render(session)


@router.delete("/sessions/{session_id}", status_code=204)
def end_session(session_id: str, engine: EngineDep) -> None:
    engine.end(session_id)


@router.post("/sessions/{session_id}/reply")
def reply(body: Reply, session: SessionDep, engine: EngineDep) -> Prompt:
    return engine.reply(session, **body.model_dump())


@router.post("/sessions/{session_id}/document")
def document(file: UploadFile, session: SessionDep, engine: EngineDep) -> Prompt:
    return engine.receive_document(session, read_upload(file))


@router.post("/sessions/{session_id}/frame")
def frame(file: UploadFile, session: SessionDep, engine: EngineDep) -> Prompt:
    """Camera guidance for one preview frame; `status` is `frame_ok` when ready to capture."""
    return engine.guide_camera(session, read_upload(file))


@router.post("/speech")
def transcribe(file: UploadFile, speech: SpeechDep) -> Transcript:
    if not speech.enabled:
        raise HTTPException(503, "Server speech recognition is not configured")
    try:
        return Transcript(**speech.transcribe(read_upload(file)))
    except (ValueError, EOFError) as error:
        raise HTTPException(422, "Expected 16-bit mono WAV audio") from error
