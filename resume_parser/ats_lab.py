"""
ATS Compatibility Lab: checks how readable a resume FILE is for parsing software.

It looks at the file itself (layout, tables, images, headers/footers, fonts,
reading order) and at the text our own parser gets from it (sections,
contact details, dates).

Findings are split into:
  confirmed  - our parser measured it in this file (e.g. no email found)
  potential  - a layout feature that SOME ATS read badly (e.g. two columns)
  passed     - checks that look fine

Our parser is not every commercial ATS: the report says so.
"""

import difflib
import re
import zipfile
from io import BytesIO

import fitz

from resume_parser.document_reader import extract_text_from_bytes
from resume_parser.sections import split_sections

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?:\+?\d[\d\s().-]{8,}\d)")
ICON_FONTS = ("fontawesome", "awesome", "material", "symbol", "wingdings", "dingbat", "icon")

DATE_FORMATS = {
    "Month YYYY (e.g. Jan 2023)": re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}\b", re.I),
    "MM/YYYY (e.g. 01/2023)": re.compile(r"\b(?:0?[1-9]|1[0-2])/\d{4}\b"),
    "YYYY-MM (e.g. 2023-01)": re.compile(r"\b\d{4}-(?:0[1-9]|1[0-2])\b"),
    "Year only (e.g. 2021 - 2023)": re.compile(r"\b(?:19|20)\d{2}\s*[-–to]+\s*(?:(?:19|20)\d{2}|present|now|current)\b", re.I),
}

DISCLAIMER = ("These checks use this project's own parser and common ATS guidance. "
              "No tool can promise how every commercial ATS will read a file.")


def _item(area, text):
    return {"area": area, "text": text}


# =========================================================
# PDF layout checks
# =========================================================

def _pdf_checks(data, report):

    doc = fitz.open(stream=data, filetype="pdf")
    report["stats"]["pages"] = len(doc)

    columns_pages, table_count, image_count, drawing_pages = [], 0, 0, 0
    header_contact, icon_fonts, order_scores = False, set(), []

    for number, page in enumerate(doc, 1):

        width, height = page.rect.width, page.rect.height
        blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]

        # Two columns: several narrow text blocks on the left AND on the right
        left = [b for b in blocks if b[0] < width * 0.35 and (b[2] - b[0]) < width * 0.55]
        right = [b for b in blocks if b[0] > width * 0.42 and (b[2] - b[0]) < width * 0.55]
        if len(left) >= 3 and len(right) >= 3:
            columns_pages.append(number)

        try:
            table_count += len(page.find_tables().tables)
        except Exception:
            pass

        image_count += len(page.get_images(full=True))
        if len(page.get_drawings()) > 60:
            drawing_pages += 1

        for b in blocks:
            if (b[3] < height * 0.07 or b[1] > height * 0.93) and (EMAIL.search(b[4]) or PHONE.search(b[4])):
                header_contact = True

        for font in page.get_fonts():
            name = (font[3] or "").lower()
            if any(k in name for k in ICON_FONTS):
                icon_fonts.add(font[3].split("+")[-1])

        plain = page.get_text().split()[:400]
        ordered = page.get_text(sort=True).split()[:400]
        if len(plain) > 40:
            order_scores.append(difflib.SequenceMatcher(None, plain, ordered).ratio())

    p, ok = report["potential"], report["passed"]

    if columns_pages:
        p.append(_item("Layout", f"Two-column layout detected on page(s) {', '.join(map(str, columns_pages))}. "
                                 "Some ATS read columns in the wrong order; a single column is safest."))
    else:
        ok.append(_item("Layout", "Single-column layout."))

    if table_count:
        p.append(_item("Tables", f"{table_count} table(s) found. Text inside tables is sometimes skipped or mixed up."))
    else:
        ok.append(_item("Tables", "No tables found."))

    if image_count or drawing_pages:
        p.append(_item("Graphics", f"{image_count} image(s){' and heavy graphics' if drawing_pages else ''} found. "
                                   "Text inside pictures, skill bars or charts cannot be read by an ATS."))
    else:
        ok.append(_item("Graphics", "No images or graphic elements that hide text."))

    if header_contact:
        p.append(_item("Header / footer", "Contact details sit in the page header or footer area. Some ATS skip these areas: "
                                          "put them in the main body too."))

    if icon_fonts:
        p.append(_item("Fonts", f"Icon font(s) used ({', '.join(sorted(icon_fonts))}). Icons are read as strange characters; "
                                "write 'Email:', 'Phone:' instead."))

    if order_scores and min(order_scores) < 0.8:
        p.append(_item("Reading order", "The text order stored in the PDF differs from the visual order. "
                                        "An ATS may read sentences mixed up; export again from a simple single-column document."))
    elif order_scores:
        ok.append(_item("Reading order", "The stored text order matches the visual order."))


# =========================================================
# DOCX layout checks
# =========================================================

def _docx_checks(data, report):

    with zipfile.ZipFile(BytesIO(data)) as z:
        names = z.namelist()
        body = z.read("word/document.xml").decode("utf-8", "ignore") if "word/document.xml" in names else ""
        headers = [z.read(n).decode("utf-8", "ignore") for n in names if re.match(r"word/(header|footer)\d*\.xml$", n)]
        media = [n for n in names if n.startswith("word/media/")]

    p, ok = report["potential"], report["passed"]

    tables = body.count("<w:tbl>")
    (p if tables else ok).append(_item("Tables", f"{tables} table(s) found. Text inside tables is sometimes skipped." if tables else "No tables found."))

    boxes = body.count("<w:txbxContent")
    if boxes:
        p.append(_item("Text boxes", f"{boxes} text box(es) found. Many ATS do not read text inside text boxes."))

    if re.search(r'<w:cols [^>]*w:num="[2-9]"', body):
        p.append(_item("Layout", "The document uses multiple columns. A single column is safest."))
    else:
        ok.append(_item("Layout", "Single-column layout."))

    header_text = " ".join(re.sub(r"<[^>]+>", " ", h) for h in headers)
    if EMAIL.search(header_text) or PHONE.search(header_text):
        p.append(_item("Header / footer", "Contact details are in the Word header or footer. Some ATS skip these: put them in the main body."))

    if media:
        p.append(_item("Graphics", f"{len(media)} image(s) inside the document. Text in pictures cannot be read."))


# =========================================================
# Text checks (our parser's view)
# =========================================================

def _text_checks(text, report):

    c, p, ok = report["confirmed"], report["potential"], report["passed"]
    words = len(text.split())
    report["stats"]["words"] = words

    if words < 120:
        c.append(_item("Text extraction", f"Only {words} words could be read. The file may be a scanned image or designed graphics."))
    else:
        ok.append(_item("Text extraction", f"{words} words read from the file."))

    odd = sum(1 for ch in text if ch == "�" or 0xE000 <= ord(ch) <= 0xF8FF)
    if odd:
        c.append(_item("Text extraction", f"{odd} unreadable character(s) found (usually icons or special fonts)."))

    sections = split_sections(text)
    found = [s for s in ("summary", "skills", "experience", "projects", "education", "certifications") if s in sections]
    report["stats"]["sections"] = found

    for key, label in (("skills", "Skills"), ("education", "Education")):
        if key not in sections:
            c.append(_item("Section headings", f"Our parser found no “{label}” heading. Use a standard heading such as “{label}”."))
    if "experience" not in sections and "projects" not in sections:
        c.append(_item("Section headings", "No “Experience” or “Projects” heading found. ATS look for these words."))
    if found:
        ok.append(_item("Section headings", "Recognised: " + ", ".join(s.capitalize() for s in found) + "."))

    has_email, has_phone = bool(EMAIL.search(text)), bool(PHONE.search(text))
    if not has_email:
        c.append(_item("Contact", "No email address found in the text."))
    if not has_phone:
        c.append(_item("Contact", "No phone number found in the text."))
    if has_email and has_phone:
        ok.append(_item("Contact", "Email and phone number found."))

    used = [name for name, rx in DATE_FORMATS.items() if rx.search(text)]
    report["stats"]["date_formats"] = used
    if len(used) > 1:
        p.append(_item("Dates", "Mixed date formats: " + "; ".join(used) + ". Use one format everywhere, e.g. “Jan 2023 – Mar 2024”."))
    elif used:
        ok.append(_item("Dates", f"One consistent date format: {used[0]}."))

    history = sections.get("experience", "")
    if history and not any(rx.search(history) for rx in DATE_FORMATS.values()):
        c.append(_item("Employment history", "The Experience section has no dates. ATS use dates to work out your experience."))
    elif history:
        ok.append(_item("Employment history", "Experience entries have dates."))


# =========================================================
# Entry point
# =========================================================

def analyze_file(filename, data):
    """
    Returns {"file_type", "confirmed", "potential", "passed", "stats", "disclaimer"}.
    """

    kind = "docx" if filename.lower().endswith(".docx") else "pdf"
    report = {"file_type": kind.upper(), "confirmed": [], "potential": [], "passed": [], "stats": {}, "disclaimer": DISCLAIMER}

    try:
        _pdf_checks(data, report) if kind == "pdf" else _docx_checks(data, report)
    except Exception:
        report["potential"].append(_item("File", "Part of the file structure could not be inspected; it may be damaged."))

    _text_checks(extract_text_from_bytes(filename, data) or "", report)

    return report
