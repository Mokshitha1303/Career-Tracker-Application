import html as html_module

from weasyprint import HTML

BULLET_CHARS = ("•", "◦", "▪", "‣", "-", "*")

# Fonts detected from PDFs (e.g. LaTeX's Computer Modern) that aren't
# installed as system fonts and would otherwise silently fall back to plain sans-serif.
FONT_FALLBACKS = {
    "cmr10": "Georgia",
    "cmr": "Georgia",
    "cmbx10": "Georgia",
}


def _css_font_name(font_name):
    return FONT_FALLBACKS.get((font_name or "").lower(), font_name or "Helvetica")


def _parse_blocks(text):
    """Group extracted lines into bullets and standalone text, re-merging
    lines that wrapped mid-sentence in the original PDF/DOCX layout."""
    blocks = []
    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        if line[0] in BULLET_CHARS and len(line) > 1 and line[1] == " ":
            blocks.append({"type": "bullet", "text": line[1:].strip()})
            continue

        if blocks and blocks[-1]["type"] == "bullet" and line[0].islower():
            blocks[-1]["text"] += " " + line
            continue

        blocks.append({"type": "text", "text": line})
    return blocks


def _render_blocks(blocks):
    parts = []
    in_list = False
    for block in blocks:
        text = html_module.escape(block["text"])
        if block["type"] == "bullet":
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{text}</li>")
        else:
            if in_list:
                parts.append("</ul>")
                in_list = False
            parts.append(f"<p>{text}</p>")
    if in_list:
        parts.append("</ul>")
    return "".join(parts)


def generate_resume_pdf(text, font_name, font_size):
    """Render edited resume text into a PDF, reflowing wrapped lines into
    proper bullets/paragraphs and using the original's detected font (with
    a fallback when that font isn't available on this system)."""
    css_font = _css_font_name(font_name)
    font_size = font_size or 11.0

    body_html = _render_blocks(_parse_blocks(text))

    html_content = f"""<!DOCTYPE html>
<html>
<head>
<style>
    @page {{ margin: 0.6in; }}
    body {{
        font-family: "{html_module.escape(css_font)}", Calibri, Arial, sans-serif;
        font-size: {font_size}pt;
        line-height: 1.25;
    }}
    p {{ margin: 0 0 3pt 0; }}
    ul {{ margin: 0 0 3pt 0; padding-left: 1.1em; }}
    li {{ margin: 0 0 2pt 0; }}
</style>
</head>
<body>
{body_html}
</body>
</html>"""

    return HTML(string=html_content).write_pdf()
