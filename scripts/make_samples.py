"""Generate fictional sample papers and scheme PDFs: `uv run python scripts/make_samples.py`."""

from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen.canvas import Canvas

OUT = Path(__file__).parents[1] / "samples"


def paper(name: str, lines: list[str]) -> None:
    image = Image.new("RGB", (1100, 150 + 85 * len(lines)), (245, 244, 238))
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(["SAMPLE - NOT A REAL DOCUMENT", *lines]):
        draw.text((60, 40 + i * 85), line, fill="black", font=ImageFont.load_default(46))
    image.save(OUT / name)


def pdf(name: str, lines: list[str]) -> None:
    canvas = Canvas(str(OUT / name), invariant=1)
    for i, line in enumerate(lines):
        canvas.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 18 if i == 0 else 12)
        canvas.drawString(72, 770 - i * 26, line)
    canvas.save()


def main() -> None:
    OUT.mkdir(exist_ok=True)
    today = date.today()
    show = "%d/%m/%Y"
    paper("aadhaar_card.png", ["Uttar Pradesh", "Name: Kamla Devi", f"DOB: 01/01/{today.year - 70}", "2345 6789 1234"])
    for name, days in (("income_certificate_expired.png", 400), ("income_certificate_valid.png", 20)):
        paper(name, ["Income Certificate", "Name: Kamla Devi", "Annual Income: Rs. 1,50,000",
                     f"Issue Date: {(today - timedelta(days=days)).strftime(show)}"])
    paper("bank_passbook.png", ["Bank Passbook", "Name: Kamla Devi", "Account No: 30211234567", "IFSC: SBIN0001234"])
    pdf("scheme_form.pdf", ["Widow Pension Scheme", "Application form", "Full name:", "Age:", "Aadhaar number:", "District:",
                            "Annual family income:", "Bank account number:", "IFSC code:"])
    pdf("scheme_eligibility.pdf", ["Eligibility", "The applicant's age must be 40 years or above.",
                                   "Annual family income must be below Rs. 2 lakh.",
                                   "The applicant must be a resident of Uttar Pradesh.",
                                   "Required documents: Aadhaar card, income certificate, bank passbook.",
                                   "The income certificate must not be more than one year old."])


if __name__ == "__main__":
    main()
