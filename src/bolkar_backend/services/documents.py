"""Read citizen documents: image checks, OCR and the mock DigiLocker."""

import io
import re
from datetime import date, timedelta
from functools import cache
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from ..domain.models import DocumentData, DocumentSpec
from ..domain.validators import IFSC
from .claude import Claude

MAX_PIXELS = 40_000_000
KEYS = {
    "aadhaar_card": ["full_name", "date_of_birth", "number", "state"],
    "income_certificate": ["full_name", "income", "issue_date"],
    "bank_passbook": ["full_name", "number", "ifsc"],
}


class UnreadableImage(Exception):
    pass


def load_image(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PIXELS:
            raise UnreadableImage
        return ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise UnreadableImage from error


def check_frame(data: bytes) -> str:
    """Camera guidance key: frame_ok, frame_dark, frame_bright, frame_far or frame_blur."""
    image = ImageOps.contain(load_image(data).convert("L"), (480, 480))
    pixels = np.asarray(image, dtype=np.float32)
    if pixels.mean() < 60:
        return "frame_dark"
    # White paper is fine; too bright means the print itself has washed out.
    if pixels.mean() > 225 and (pixels < 140).mean() < 0.002:
        return "frame_bright"
    edges = np.abs(np.diff(pixels, axis=1))[:-1] + np.abs(np.diff(pixels, axis=0))[:, :-1]
    if _covered(edges) < 0.35:
        return "frame_far"
    laplacian = 4 * pixels[1:-1, 1:-1] - pixels[:-2, 1:-1] - pixels[2:, 1:-1] - pixels[1:-1, :-2] - pixels[1:-1, 2:]
    return "frame_blur" if laplacian.var() < 60 else "frame_ok"


def _covered(edges: np.ndarray, grid: int = 6) -> float:
    """Share of the frame holding print; a distant paper fills only the middle."""
    rows = [cell for row in np.array_split(edges, grid, axis=0) for cell in np.array_split(row, grid, axis=1)]
    return sum((cell > 24).mean() > 0.005 for cell in rows) / len(rows)


class DocumentReader:
    def __init__(self, claude: Claude):
        self._claude = claude

    def read(self, spec: DocumentSpec, data: bytes, source: str) -> DocumentData | None:
        """Extracted values, or None when the paper could not be read."""
        image = ImageOps.contain(load_image(data), (1800, 1800))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=90)
        result = self._claude.read_document(buffer.getvalue(), "image/jpeg", spec.label.get("en", spec.id))
        if result:
            clean, engine = _clean(result.model_dump(), spec.id), self._claude.model
        else:
            # Browsers mirror webcam photos, which look like unreadable print.
            clean = _ocr_values(image, spec.id) or _ocr_values(ImageOps.mirror(image), spec.id)
            engine = "rapidocr"
        return DocumentData(type=spec.id, source=source, values=clean, extracted_by=engine) if clean else None


@cache
def _ocr_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def _ocr_lines(image: Image.Image) -> list[str]:
    result, _ = _ocr_engine()(np.asarray(image)[:, :, ::-1])
    return [text for _, text, confidence in result or [] if float(confidence) >= 0.6]


def _ocr_values(image: Image.Image, doc_id: str) -> dict[str, Any]:
    return _clean(parse_text(_ocr_lines(image), doc_id), doc_id)


_DATE = r"(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})"


def parse_text(lines: list[str], doc_id: str) -> dict[str, Any]:
    text = "\n".join(lines)
    number = (r"(?<!\d)(\d{4} ?\d{4} ?\d{4})(?!\d)" if doc_id == "aadhaar_card"
              else r"(?:account|a/c)[^\d\n]{0,20}\n?\s*([\d ]{9,24})")
    return {
        "full_name": _name(lines),
        "date_of_birth": _date(text, r"(?:dob|date\s*of\s*birth|birth)"),
        "issue_date": _date(text, r"(?:issue\s*date|date\s*of\s*issue|issued\s*on|issued|dated)"),
        "income": _income(text),
        "number": re.sub(r"\D", "", m[1]) if (m := re.search(number, text, re.I)) else None,
        "ifsc": m[0] if (m := IFSC.search(text.upper().replace(" ", ""))) else None,
        "state": "Uttar Pradesh" if re.search(r"uttar\s*pradesh", text, re.I) else None,
    }


def _name(lines: list[str]) -> str | None:
    for i, line in enumerate(lines):
        match = re.match(r"\s*(?:full\s*|account\s*holder\s*)?name\s*[:\-.]?\s*(.*)", line, re.I)
        if match:
            value = match[1].strip(" :.-") or (lines[i + 1] if i + 1 < len(lines) else "")
            # OCR often drops the space between words.
            value = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", value)
            return value.title() if re.fullmatch(r"[A-Za-z .]{2,60}", value) else None
    return None


def _date(text: str, label: str) -> str | None:
    match = re.search(label + r"[^\d\n]{0,20}\n?\s*" + _DATE, text, re.I)
    if not match:
        return None
    try:
        return date(int(match[3]), int(match[2]), int(match[1])).isoformat()
    except ValueError:
        return None


def _income(text: str) -> int | None:
    match = re.search(r"income[^\d\n]{0,30}\n?[^\d\n]{0,8}(\d[\d,]{2,12})", text, re.I)
    return int(match[1].replace(",", "")) if match else None


def _clean(values: dict[str, Any], doc_id: str) -> dict[str, Any]:
    """Keep only well-formed values this kind of document can carry."""
    keys = KEYS.get(doc_id) or list(values)
    clean = {k: v for k in keys if (v := values.get(k)) not in (None, "")}
    for key in ("date_of_birth", "issue_date"):
        try:
            date.fromisoformat(clean.get(key, "2000-01-01"))
        except ValueError:
            clean.pop(key, None)
    lengths = {"aadhaar_card": (12, 12)}.get(doc_id, (9, 18))
    if "number" in clean and not (clean["number"].isdigit() and lengths[0] <= len(clean["number"]) <= lengths[1]):
        del clean["number"]
    if "ifsc" in clean and not IFSC.fullmatch(clean["ifsc"]):
        del clean["ifsc"]
    return clean


def years_ago(years: int, extra_days: int = 0) -> date:
    return date.today() - timedelta(days=round(365.25 * years) + extra_days)


def digilocker(spec: DocumentSpec) -> DocumentData:
    """Mock DigiLocker: sample papers for the fictional citizen Kamla Devi."""
    birth = date(date.today().year - 70, 1, 1).isoformat()
    samples = {
        "aadhaar_card": {"full_name": "Kamla Devi", "date_of_birth": birth, "number": "234567891234", "state": "Uttar Pradesh"},
        "income_certificate": {"full_name": "Kamla Devi", "income": 150000,
                               "issue_date": (date.today() - timedelta(days=20)).isoformat()},
        "bank_passbook": {"full_name": "Kamla Devi", "number": "30211234567", "ifsc": "SBIN0001234"},
    }
    values = samples.get(spec.id) or {"full_name": "Kamla Devi", "issue_date": (date.today() - timedelta(days=20)).isoformat()}
    return DocumentData(type=spec.id, source="digilocker", values=values, extracted_by="digilocker-mock")
