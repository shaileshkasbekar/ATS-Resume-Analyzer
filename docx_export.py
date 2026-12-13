"""
Resume document -> Word (.docx), with Python's zipfile only (no extra library).

A .docx file is a zip folder of XML files. We write the smallest valid set:
content types, relationships, styles and the document. The layout is
ATS-friendly on purpose: one column, real headings, plain paragraphs,
no tables, text boxes, images, headers or footers.

Input is the same document dict that templates/resume_doc.html renders
(from resume_builder.build_resume or resume_form.form_to_doc).
"""

import io
import re
import zipfile
from xml.sax.saxutils import escape

FONTS = {"classic": "Times New Roman", "modern": "Calibri", "technical": "Calibri", "fresher": "Calibri"}
ACCENT = {"classic": "222222", "modern": "3730A3", "technical": "222222", "fresher": "0F5132"}

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""

ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _xml_text(text):
    """Escaped text without characters that are not allowed in XML."""

    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]", "", str(text or ""))

    return escape(text)


def _styles(template):

    font = FONTS.get(template, "Calibri")
    accent = ACCENT.get(template, "222222")
    size = 21 if template == "classic" else 20          # half-points: 10.5pt / 10pt

    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles {W_NS}>
<w:docDefaults>
<w:rPrDefault><w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}" w:eastAsia="{font}"/><w:sz w:val="{size}"/><w:lang w:val="en-IN"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="40" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault>
</w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
<w:pPr><w:spacing w:after="40"/>{'<w:jc w:val="center"/>' if template == "classic" else ""}</w:pPr>
<w:rPr><w:b/><w:color w:val="{accent}"/><w:sz w:val="40"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>
<w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="{accent}"/></w:pBdr><w:outlineLvl w:val="0"/></w:pPr>
<w:rPr><w:b/><w:caps/><w:color w:val="{accent}"/><w:sz w:val="23"/></w:rPr></w:style>
</w:styles>"""


def _paragraph(text, style=None, bold=False, indent=False, center=False, size=None):

    ppr = ""
    if style or indent or center:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") \
              + ('<w:ind w:left="284" w:hanging="170"/>' if indent else "") \
              + ('<w:jc w:val="center"/>' if center else "") + "</w:pPr>"

    rpr = ""
    if bold or size:
        rpr = "<w:rPr>" + ("<w:b/>" if bold else "") + (f'<w:sz w:val="{size}"/>' if size else "") + "</w:rPr>"

    return f'<w:p>{ppr}<w:r>{rpr}<w:t xml:space="preserve">{_xml_text(text)}</w:t></w:r></w:p>'


def doc_to_docx(doc):
    """Returns the .docx file as bytes."""

    template = doc.get("template", "modern")
    center = template == "classic"

    body = [_paragraph(doc.get("name") or "Your Name", style="Title")]

    if doc.get("headline"):
        body.append(_paragraph(doc["headline"], center=center, size=22))
    if doc.get("contact"):
        body.append(_paragraph(doc["contact"], center=center, size=18))

    for section in doc.get("sections", []):

        body.append(_paragraph(section["title"], style="Heading1"))

        for item in section["items"]:
            if item.get("strong"):
                body.append(_paragraph(item["text"], bold=True))
            elif item.get("bullet"):
                body.append(_paragraph("- " + item["text"], indent=True))
            else:
                body.append(_paragraph(item["text"]))

    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {W_NS}><w:body>'
                + "".join(body)
                + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                  '<w:pgMar w:top="850" w:right="850" w:bottom="850" w:left="850" w:header="0" w:footer="0" w:gutter="0"/>'
                  '</w:sectPr></w:body></w:document>')

    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:title>{_xml_text((doc.get("name") or "Resume") + " - Resume")}</dc:title>'
            f'<dc:creator>{_xml_text(doc.get("name") or "")}</dc:creator></cp:coreProperties>')

    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", ROOT_RELS)
        archive.writestr("word/_rels/document.xml.rels", DOC_RELS)
        archive.writestr("word/styles.xml", _styles(template))
        archive.writestr("word/document.xml", document)
        archive.writestr("docProps/core.xml", core)

    return buffer.getvalue()


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
