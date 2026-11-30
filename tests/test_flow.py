import io
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from bolkar_backend.app import create_app
from bolkar_backend.config import Settings
from bolkar_backend.domain import rules
from bolkar_backend.domain.models import Application, Scheme
from bolkar_backend.services.documents import check_frame, parse_text
from bolkar_backend.services.seed import DEMO_APPLICATION, DEMO_CITIZEN, _demo_application, load_demo_scheme
from bolkar_backend.services.store import mask

CODE = {"X-Official-Code": "secret"}


@pytest.fixture
def client():
    settings = Settings(database=":memory:", official_code="secret", cors_origins=[], sarvam_key="", claude_model="test", claude_enabled=False)
    return TestClient(create_app(settings))


class Citizen:
    def __init__(self, client, citizen_id="citizen-0001"):
        self.client = client
        self.prompt = client.post("/api/sessions", json={"citizen_id": citizen_id}).json()

    @property
    def step(self):
        return self.prompt["step"]

    def _post(self, **body):
        response = self.client.post(f"/api/sessions/{self.prompt['session_id']}/reply", json=body)
        assert response.status_code == 200, response.text
        self.prompt = response.json()
        return self.prompt

    def say(self, *texts):
        for text in texts:
            self._post(text=text)
        return self.prompt

    def tap(self, option):
        return self._post(option=option)

    def send(self, image):
        self.prompt = self.client.post(f"/api/sessions/{self.prompt['session_id']}/document", files={"file": image}).json()
        return self.prompt

    @property
    def spoken(self):
        return " ".join(s["text"] for s in self.prompt["speech"])

    def to_form(self):
        self.say("हिंदी", "old age wali pension", "haan")
        assert self.step == "ask_field"

    def fill(self, age="sattar saal", name="Kamla Devi", income="डेढ़ लाख"):
        self.to_form()
        for answer in (name, age, "महिला", "2345 6789 1234", "सीतापुर", income, "30211234567", "SBIN0001234"):
            self.say(answer)
            assert self.step == "confirm_field", (answer, self.prompt)
            self.say("ha ji")

    def digilocker(self, times=1):
        for _ in range(times):
            assert self.step == "ask_document", self.prompt
            self.say("DigiLocker", "haan")
            assert self.step == "confirm_document"
            self.say("sahi hai")

    def finish(self):
        for _ in range(3):
            assert self.step == "review", self.prompt
            self.say("haan")
        assert self.step == "submit"
        self.say("haan")
        assert self.step == "submit", "a plain yes must not submit"
        self.say("haan, submit karo")
        assert self.step == "otp"
        self.say(self.prompt["demo_code"])
        assert self.step == "submitted"


def test_full_voice_application(client):
    c = Citizen(client)
    assert [s["lang"] for s in c.prompt["speech"]] == ["hi", "en"]
    c.fill()
    c.digilocker(2)
    c.say("DigiLocker")
    assert "डेमो" in c.prompt["value"]
    c.say("haan", "haan")
    assert "अच्छी खबर" in c.spoken and "अच्छी खबर" in c.prompt["display"]
    c.finish()
    app = client.get("/api/official/applications", headers=CODE).json()[0]
    assert app["bucket"] == "eligible" and app["values"]["income"] == 150000


def test_nothing_is_saved_without_confirmation(client):
    c = Citizen(client)
    c.to_form()
    c.say("Kamla Devi", "nahi")
    assert c.step == "ask_field" and c.prompt["title"] == "नाम"


def test_readback_and_vague_income(client):
    c = Citizen(client)
    c.to_form()
    c.say("Kamla Devi", "haan", "sattar saal")
    assert "आपकी उम्र 70 साल, सही है?" in c.spoken
    c.say("nahi, bahattar saal")
    assert c.step == "confirm_field" and "72" in c.spoken
    c.say("haan", "महिला", "haan", "2345 6789")
    assert c.step == "ask_field" and c.prompt["value"] == "2345 6789"
    c.say("1234")
    assert c.prompt["value"] == "2345 6789 1234"
    c.say("haan", "Sitapur", "haan", "do lakh se kam")
    assert c.step == "ask_field" and "सही रकम" in c.spoken


def test_two_failures_open_tap_choices(client):
    c = Citizen(client)
    c.to_form()
    c.say("Kamla Devi", "haan")
    c._post(text="sattar", confidence=0.2)
    assert "मुझे ठीक से सुनाई नहीं दिया" in c.spoken and not c.prompt["tap_open"]
    c._post(noisy=True)
    assert c.prompt["tap_open"] and c.prompt["tap"]["type"] == "number"
    c._post(text="70", tapped=True)
    assert c.step == "confirm_field"


def test_commands_anywhere(client):
    c = Citizen(client)
    c.to_form()
    c.say("Kamla Devi", "haan", "sattar", "haan")
    assert c.prompt["title"] == "लिंग"
    c.say("phir se boliye")
    assert c.prompt["title"] == "लिंग" and c.prompt["speech"]
    c.say("nahi, umar badlo")
    assert c.prompt["title"] == "उम्र"
    c.say("65 saal", "haan")
    assert c.prompt["title"] == "लिंग"
    c.say("peeche")
    assert c.prompt["title"] == "उम्र"
    c.say("bhasha badlo", "English")
    assert c.prompt["language"] == "en"


def test_age_mismatch_is_asked_gently_and_document_can_win(client):
    c = Citizen(client)
    c.fill(age="pachhattar saal")
    c.digilocker(1)
    while c.step == "ask_document":
        c.digilocker(1)
    assert c.step == "mismatch" and "कौन सा सही है" in c.spoken
    c.say("sattar")
    c.finish()
    app = client.get("/api/official/applications", headers=CODE).json()[0]
    assert app["values"]["age"] == 70 and app["bucket"] == "eligible"


def test_keeping_a_mismatch_needs_correction(client):
    c = Citizen(client)
    c.fill(age="pachhattar saal")
    c.digilocker(3)
    c.say("maine jo bataya")
    assert c.step == "eligibility"
    c.say("aage badho")
    c.finish()
    app = client.get("/api/official/applications", headers=CODE).json()[0]
    assert app["bucket"] == "needs_correction" and app["findings"][0]["source_document"] == "aadhaar_card"


def test_income_over_limit_is_not_eligible(client):
    c = Citizen(client)
    c.fill(income="teen lakh")
    c.digilocker(3)
    c.say("maine jo bataya", "aage badho")
    c.finish()
    assert client.get("/api/official/applications", headers=CODE).json()[0]["bucket"] == "not_eligible"


def test_correction_loop(client):
    app = next(a for a in client.get("/api/official/applications", headers=CODE).json() if a["id"] == DEMO_APPLICATION)
    assert app["bucket"] == "needs_correction"
    assert [(f["rule_id"], f["source_document"]) for f in app["findings"]] == [("income_certificate_valid", "income_certificate")]
    url = f"/api/official/applications/{DEMO_APPLICATION}/decision"
    body = {"action": "correction", "version": 1, "findings": ["income_certificate_valid"], "targets": ["doc:income_certificate"]}
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, json=body | {"findings": []}, headers=CODE).status_code == 422
    assert client.post(url, json=body | {"targets": ["doc:nope"]}, headers=CODE).status_code == 422
    assert client.post(url, json=body, headers=CODE).status_code == 200
    assert client.post(url, json=body, headers=CODE).status_code == 409

    c = Citizen(client, DEMO_CITIZEN)
    assert c.step == "status" and "एक साल से पुराना है। तहसील ऑफिस" in c.spoken
    c.say("haan")
    c.digilocker(1)
    c.finish()
    app = next(a for a in client.get("/api/official/applications", headers=CODE).json() if a["id"] == DEMO_APPLICATION)
    assert (app["version"], app["status"], app["bucket"], app["reference"]) == (2, "submitted", "eligible", "BK-10001")
    assert client.post(url, json=body, headers=CODE).status_code == 409, "stale review of version 1"
    assert client.post(url, json={"action": "approve", "version": 2}, headers=CODE).status_code == 200
    assert "मंज़ूर हो गया" in Citizen(client, DEMO_CITIZEN).spoken


def test_status_follows_official_while_open(client):
    c = Citizen(client, DEMO_CITIZEN)
    assert c.prompt["status"] == "submitted"
    client.post(f"/api/official/applications/{DEMO_APPLICATION}/decision", json={"action": "approve", "version": 1}, headers=CODE)
    assert client.get(f"/api/sessions/{c.prompt['session_id']}").json()["status"] == "approved"


@pytest.mark.parametrize("age_days,ok", [(365, True), (366, False), (-1, False)])
def test_certificate_age_boundary(age_days, ok):
    scheme = load_demo_scheme()
    app = _demo_application(scheme)
    app.documents["income_certificate"].values["issue_date"] = (date.today() - timedelta(days=age_days)).isoformat()
    assert (rules.evaluate(scheme, app) == []) is ok


@pytest.mark.parametrize("field,value,bucket", [("age", 60, "eligible"), ("age", 59, "not_eligible"), ("income", 199999, "eligible"),
                                                ("income", 200000, "not_eligible"), ("district", "Patna", "not_eligible")])
def test_rule_boundaries(field, value, bucket):
    scheme = load_demo_scheme()
    app = _demo_application(scheme)
    app.documents["income_certificate"].values["issue_date"] = date.today().isoformat()
    app.values[field] = value
    assert rules.bucket_for(rules.evaluate(scheme, app)) == bucket


def test_missing_documents_are_reported():
    scheme = load_demo_scheme()
    app = Application(citizen_id="x", scheme_id=scheme.id, values=_demo_application(scheme).values)
    assert {f.rule_id for f in rules.evaluate(scheme, app)} == {f"document_{d.id}" for d in scheme.documents}


def test_published_scheme_drives_the_questions(client):
    scheme = client.get("/api/official/schemes", headers=CODE).json()[0]
    scheme["fields"] = [f for f in scheme["fields"] if f["id"] in ("age", "income", "district")]
    scheme["fields"].append({"id": "village", "type": "text", "label": {"en": "village"}})
    scheme["documents"], scheme["rules"] = [], [r for r in scheme["rules"] if r["id"] == "age_minimum"]
    url = f"/api/official/schemes/{scheme['id']}"
    assert client.put(url, json=scheme, headers=CODE).json()["status"] == "draft"
    c = Citizen(client)
    c.say("हिंदी", "pension")
    assert c.step == "scheme", "drafts must not reach citizens"
    assert client.post(f"{url}/publish", headers=CODE).status_code == 200
    c.say("pension", "haan", "sattar", "haan")
    assert c.prompt["title"] == "ज़िला"


def test_broken_scheme_cannot_be_published(client):
    scheme = client.get("/api/official/schemes", headers=CODE).json()[0]
    scheme["rules"][0]["fact"] = "shoe_size"
    client.put(f"/api/official/schemes/{scheme['id']}", json=scheme, headers=CODE)
    response = client.post(f"/api/official/schemes/{scheme['id']}/publish", headers=CODE)
    assert response.status_code == 422 and "shoe_size" in response.json()["detail"]


def picture(lines, size=(1000, 640)):
    image = Image.new("RGB", size, (245, 244, 238))
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((50, 40 + i * 80), line, fill="black", font=ImageFont.load_default(46))
    return image


def png(image):
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


OLD = (date.today() - timedelta(days=400)).strftime("%d/%m/%Y")
CERTIFICATE = ["Government of Uttar Pradesh", "Income Certificate", "Name: Kamla Devi", "Annual Income: Rs. 1,50,000", f"Issue Date: {OLD}"]


@pytest.mark.parametrize("change", [lambda x: x, ImageOps.mirror], ids=["normal", "mirrored webcam"])
def test_real_ocr_of_expired_certificate(client, change):
    c = Citizen(client)
    c.fill()
    c.digilocker(1)
    c.tap("upload")
    c.send(png(change(picture(CERTIFICATE))))
    assert c.step == "confirm_document", c.prompt
    assert {r["id"] for r in c.prompt["sections"][0]["rows"]} == {"full_name", "income", "issue_date"}
    c.say("haan")
    c.digilocker(1)
    assert c.step == "eligibility" and "एक साल से पुराना" in c.spoken


@pytest.mark.parametrize("data", [b"not an image", png(Image.new("RGB", (400, 300), "white"))])
def test_unreadable_document_is_not_accepted(client, data):
    c = Citizen(client)
    c.fill()
    c.tap("camera")
    c.send(data)
    assert c.step == "ask_document" and "ठीक से पढ़ा नहीं गया" in c.spoken


def test_aadhaar_and_passbook_parsing():
    aadhaar = parse_text(["Uttar Pradesh", "Name: KamlaDevi", "DOB: 01/01/1956", "2345 6789 1234"], "aadhaar_card")
    assert (aadhaar["full_name"], aadhaar["date_of_birth"], aadhaar["number"]) == ("Kamla Devi", "1956-01-01", "234567891234")
    passbook = parse_text(["Name: Kamla Devi", "Account No: 30211234567", "IFSC: SBIN0001234"], "bank_passbook")
    assert (passbook["number"], passbook["ifsc"]) == ("30211234567", "SBIN0001234")


def test_camera_guidance():
    sheet = picture([x + " ---- " + x for x in CERTIFICATE * 2], (1000, 840))
    far = Image.new("RGB", (1600, 1200), (150, 150, 150))
    far.paste(sheet.resize((300, 250)), (650, 470))
    assert check_frame(png(sheet)) == "frame_ok"
    assert check_frame(png(sheet.point(lambda v: v // 8))) == "frame_dark"
    assert check_frame(png(sheet.point(lambda v: min(255, v + 12)))) == "frame_ok", "clean white paper"
    assert check_frame(png(sheet.point(lambda v: min(255, v + 200)))) == "frame_bright"
    assert check_frame(png(far)) == "frame_far"
    assert check_frame(png(sheet.filter(ImageFilter.GaussianBlur(6)))) in ("frame_blur", "frame_far")


def test_audit_masks_identity_numbers(client):
    assert mask('"2345 6789 1234"') == '"XXXX1234"'
    c = Citizen(client)
    c.fill()
    log = client.get("/api/official/audit", headers=CODE).text
    assert "answer_parsed" in log and "234567891234" not in log and "2345 6789 1234" not in log


def test_unknown_session_and_bad_option(client):
    assert client.get("/api/sessions/nope").status_code == 404
    c = Citizen(client)
    c.tap("submit")
    assert c.step == "language"


def test_seed_scheme_is_publishable():
    assert rules.publish_problems(Scheme.model_validate(load_demo_scheme())) == []


def test_scheme_pdfs_become_a_reviewable_draft(client):
    samples = Path(__file__).parents[1] / "samples"
    files = {k: (f"{k}.pdf", (samples / f"scheme_{k}.pdf").read_bytes(), "application/pdf") for k in ("form", "eligibility")}
    draft = client.post("/api/official/schemes/extract", files=files, headers=CODE).json()
    assert draft["status"] == "draft" and draft["name"]["en"] == "Widow Pension Scheme"
    assert len(draft["fields"]) == 7 and len(draft["documents"]) == 3
    values = {r["id"]: r["value"] for r in draft["rules"]}
    assert values["age_minimum"] == 40 and values["income_limit"] == 200000
    assert {"state_resident", "income_certificate_valid"} <= set(values)
    # The seed's "sixty" message must not survive a different limit.
    assert next(r for r in draft["rules"] if r["id"] == "age_minimum")["message"] == {}
    bad = {k: ("x.pdf", b"not a pdf", "application/pdf") for k in files}
    assert client.post("/api/official/schemes/extract", files=bad, headers=CODE).status_code == 422
