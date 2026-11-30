# Bolkar backend

The FastAPI service behind **Bolkar**, a voice-first app that helps Indian citizens apply for government
schemes by speaking. It runs the conversation, understands Hindi, English and Hinglish answers, reads
documents, checks eligibility and serves the officials' dashboard.

| Project | Repository |
| --- | --- |
| **Backend (this one)** | https://github.com/OPTRONIX-10/bolkar_backend |
| Citizen app (Flutter) | https://github.com/OPTRONIX-10/bolkar_mobile |
| Officials' dashboard (React) | https://github.com/OPTRONIX-10/bolkar_web |

## Run everything with Docker

The [submission repository](https://github.com/OPTRONIX-10/scaler-x-whisperflow-hack) starts the backend, citizen app
and dashboard with `docker compose up --build`, at http://localhost:3000. No keys are needed.

## Run

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer.

```bash
git clone https://github.com/OPTRONIX-10/bolkar_backend.git
cd bolkar_backend
uv sync
uv run bolkar-backend
```

The API is at http://localhost:8000 and its interactive docs at http://localhost:8000/docs.
The first start creates `bolkar.db` with the Old Age Pension scheme and one demo application whose
income certificate has expired.

The server listens on all network interfaces, so other devices on the same network can reach it.

## Settings

No key is needed. To change a setting, copy `.env.example` to `.env`.

| Variable | Purpose | Default |
| --- | --- | --- |
| `SARVAM_API_KEY` | Sarvam AI speech to text | Off: the app uses the phone's recogniser |
| `ANTHROPIC_API_KEY` | Claude for messy answers, document photos, scheme PDFs and note translation | Off: local parser, OCR and keywords |
| `BOLKAR_CLAUDE_MODEL` | Claude model | `claude-opus-5-5` |
| `BOLKAR_OFFICIAL_CODE` | Dashboard access code | `block-office-demo` |
| `BOLKAR_CORS_ORIGINS` | Allowed web origins, comma separated | `http://localhost:5173,http://localhost:5180` |
| `BOLKAR_DB` | SQLite file | `bolkar.db` |

Turning on a key sends data to that provider: spoken audio to Sarvam, and answers, document photos, notes
and scheme PDFs to Anthropic.

## How it works

The backend is a state machine. Each turn, the app sends what the citizen said or pressed and gets back one
`Prompt`: the text to show, the text to speak, an icon, buttons and the kind of input.

1. Global commands run first: repeat, go back, change language, or a correction such as "umar badlo".
2. Otherwise the current step handles the answer.
3. `advance()` picks what comes next: pending corrections, the next question, the next document, mismatches,
   eligibility problems, then review and submission.

An LLM never chooses the screen or decides eligibility. It may suggest a value when the local parser cannot
understand an answer. The value must pass the same format checks, and the citizen must confirm it.

```text
src/bolkar_backend/
  api/        HTTP endpoints for citizens and officials
  dialog/     Conversation steps and the engine that runs them
  domain/     Models, eligibility rules, cross-checks, validators, districts
  language/   Number, answer, intent and name parsing in both scripts; every spoken phrase
  services/   Storage, audit log, OCR, Claude, Sarvam, PDF extraction, seed data
  data/       The Old Age Pension scheme as JSON
samples/      Fictional papers and scheme PDFs
scripts/      Generates the samples
tests/
```

## API

`openapi.json` is the full contract.

| Citizen | |
| --- | --- |
| `GET /api/config` | Which speech recogniser to use |
| `POST /api/sessions` | Start a conversation |
| `GET` / `DELETE /api/sessions/{id}` | Current prompt / end the session |
| `POST /api/sessions/{id}/reply` | Send speech, typed text or a button press |
| `POST /api/sessions/{id}/document` | Upload a document photo |
| `POST /api/sessions/{id}/frame` | Camera guidance for one frame |
| `POST /api/speech` | Transcribe audio (needs the Sarvam key) |

| Official (header `X-Official-Code`) | |
| --- | --- |
| `GET /api/official/session` | Check the access code |
| `GET /api/official/applications` | List applications |
| `POST /api/official/applications/{id}/decision` | Approve, reject or request correction |
| `GET /api/official/schemes` | List schemes |
| `POST /api/official/schemes/extract` | Draft a scheme from two PDFs |
| `PUT /api/official/schemes/{id}` | Save edits |
| `POST /api/official/schemes/{id}/publish` | Publish |
| `GET /api/official/audit` | Audit log |
| `POST /api/official/demo/reset` | Reset the demo application |

## Test

```bash
uv run pytest
```

107 tests cover Hindi and Hinglish parsing in both scripts, rule boundaries, the whole conversation, the
correction loop, real OCR on generated images, scheme extraction and audit masking.

To refresh the sample papers, whose dates are relative to the day they are made:

```bash
uv run python scripts/make_samples.py
```

## Limits

- DigiLocker, OTP and government submission are mocks. Aadhaar numbers are checked for length only.
- Citizens are identified by a random id and officials by one shared code. There is no real sign-in.
- Answers and extracted values are stored unencrypted in SQLite. Document photos are processed in memory
  and never saved. Audit entries mask long numbers such as Aadhaar and bank accounts, but not names.
- OCR was tested on clean, printed English samples. Hindi-only papers and real Aadhaar layouts are likely to
  be missed. A live camera test also missed an issue date. If a value used only for a cross-check is missing,
  that check is skipped.
- Keyword PDF extraction only recognises common pension-form words.
- The Claude and Sarvam integrations are written but have not yet been run with real keys.

Use fictional data only.
