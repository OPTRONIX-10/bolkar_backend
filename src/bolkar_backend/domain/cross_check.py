"""Compare what the citizen said with what a document shows."""

import re
from datetime import date
from typing import Any

from ..language.text import skeleton
from .models import Application, Discrepancy, Scheme


def find_mismatches(scheme: Scheme, application: Application, doc_id: str) -> list[Discrepancy]:
    spec, data = scheme.document(doc_id), application.documents.get(doc_id)
    if not spec or not data:
        return []
    found = []
    for field, key in spec.cross_checks.items():
        spoken, shown = application.values.get(field), document_value(data.values, key)
        if spoken is not None and shown is not None and not same(field, spoken, shown):
            found.append(Discrepancy(field=field, document=doc_id, spoken=spoken, in_document=shown))
    return found


def document_value(values: dict[str, Any], key: str) -> Any:
    return age_from(values.get("date_of_birth")) if key == "age" else values.get(key)


def age_from(birth: str | None, today: date | None = None) -> int | None:
    try:
        born = date.fromisoformat(birth or "")
    except ValueError:
        return None
    today = today or date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def same(field: str, spoken: Any, shown: Any) -> bool:
    if field == "full_name":
        return skeleton(str(spoken)) == skeleton(str(shown))
    return _clean(spoken) == _clean(shown)


def _clean(value: Any) -> str:
    return re.sub(r"\W", "", str(value)).casefold()
