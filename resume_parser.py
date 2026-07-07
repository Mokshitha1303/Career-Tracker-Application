import io
from collections import Counter

import pdfplumber
from docx import Document


def extract_text(file_bytes, filename):
    """Extract plain text from an uploaded PDF or DOCX resume."""
    filename = filename.lower()

    if filename.endswith(".pdf"):
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)

    if filename.endswith(".docx"):
        document = Document(io.BytesIO(file_bytes))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)

    raise ValueError("Unsupported file type. Please upload a PDF or DOCX file.")


def _clean_font_name(raw_name):
    """Strip PDF subset prefixes (e.g. 'ABCDEF+Calibri') and style suffixes."""
    name = raw_name.split("+")[-1]
    name = name.split("-")[0]

    known_aliases = {
        "ArialMT": "Arial",
        "TimesNewRomanPSMT": "Times New Roman",
        "TimesNewRomanPS": "Times New Roman",
        "Helvetica": "Helvetica",
        "CalibriMT": "Calibri",
    }
    return known_aliases.get(name, name)


def extract_font_info(file_bytes, filename):
    """Detect the dominant body font name/size used in the resume.

    Returns (font_name, font_size). Falls back to a sensible default
    if detection isn't possible (e.g. DOCX with no explicit run styling).
    """
    filename = filename.lower()

    if filename.endswith(".pdf"):
        counts = Counter()
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                for char in page.chars:
                    size = round(char.get("size", 0) * 2) / 2  # nearest 0.5pt
                    if size <= 0:
                        continue
                    counts[(char.get("fontname", ""), size)] += 1

        if counts:
            (raw_font, size), _ = counts.most_common(1)[0]
            return _clean_font_name(raw_font), size

    if filename.endswith(".docx"):
        document = Document(io.BytesIO(file_bytes))
        counts = Counter()
        for paragraph in document.paragraphs:
            for run in paragraph.runs:
                if run.font.name and run.font.size:
                    counts[(run.font.name, run.font.size.pt)] += 1

        if counts:
            (font, size), _ = counts.most_common(1)[0]
            return font, size

    return "Helvetica", 11.0
