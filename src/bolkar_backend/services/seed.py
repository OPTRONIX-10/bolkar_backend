"""Demo data: the Old Age Pension scheme and one application with an expired certificate."""

from datetime import date, timedelta

from ..config import PACKAGE_DIR
from ..domain import rules
from ..domain.models import Application, Scheme
from .documents import digilocker
from .store import Store

DEMO_CITIZEN = "demo-kamla-devi"
DEMO_APPLICATION = "demo-application"


def load_demo_scheme() -> Scheme:
    return Scheme.model_validate_json((PACKAGE_DIR / "data" / "old_age_pension.json").read_text("utf-8"))


def seed(store: Store, reset: bool = False) -> None:
    scheme = load_demo_scheme()
    if store.scheme(scheme.id) is None:
        store.save_scheme(scheme)
    if reset or store.application(DEMO_APPLICATION) is None:
        store.save_application(_demo_application(store.scheme(scheme.id) or scheme))


def _demo_application(scheme: Scheme) -> Application:
    documents = {d.id: digilocker(d).model_copy(update={"confirmed": True, "source": "upload", "extracted_by": "seed"}) for d in scheme.documents}
    # Relative to today, so the demo certificate is always just over a year old.
    documents["income_certificate"].values["issue_date"] = (date.today() - timedelta(days=400)).isoformat()
    application = Application(
        id=DEMO_APPLICATION, reference="BK-10001", citizen_id=DEMO_CITIZEN, scheme_id=scheme.id, scheme_name=scheme.name,
        language="hi", status="submitted", version=1, documents=documents,
        values={"full_name": "Kamla Devi", "age": 70, "gender": "female", "aadhaar": "234567891234", "district": "Sitapur",
                "income": 150000, "bank_account": "30211234567", "ifsc": "SBIN0001234"},
    )
    application.findings = rules.evaluate(scheme, application)
    application.bucket = rules.bucket_for(application.findings)
    return application
