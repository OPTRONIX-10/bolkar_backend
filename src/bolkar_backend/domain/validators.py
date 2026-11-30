"""Format checks. Every value passes here, whoever produced it (parser, LLM or OCR)."""

import re
from typing import Any

from .models import FieldSpec, FieldType

IFSC = re.compile(r"[A-Z]{4}0[A-Z0-9]{6}")


def validate(field: FieldSpec, value: Any) -> bool:
    match field.type:
        case FieldType.AGE:
            return _is_int(value) and 1 <= value <= 120
        case FieldType.MONEY:
            return _is_int(value) and 0 <= value <= 100_000_000
        case FieldType.DIGITS:
            low, high = field.min_digits or 1, field.max_digits or 20
            return isinstance(value, str) and value.isascii() and value.isdigit() and low <= len(value) <= high
        case FieldType.IFSC:
            return isinstance(value, str) and IFSC.fullmatch(value) is not None
        case FieldType.CHOICE:
            return value in {c.value for c in field.choices}
        case FieldType.NAME | FieldType.DISTRICT:
            return isinstance(value, str) and 0 < len(value) <= 80 and not any(c.isdigit() for c in value)
        case _:
            return isinstance(value, str) and 0 < len(value) <= 200


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
