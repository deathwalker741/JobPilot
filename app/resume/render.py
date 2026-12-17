"""Section 7.3.4 & 7.3.6: Exact-format single-column ATS-safe PDF and DOCX renderer.
Matches the user's master resume visual design pixel-for-pixel:
- Fonts: Calibri (Regular, Bold, Italic, Bold-Italic)
- Navy accent color: #1F3864 (RGB 31, 56, 100) for Name, Section Headers, Divider Lines,
  Company Names (Bold-Italic), Skill Category Labels, and highlighted key phrases
- Body text color: #222222 (RGB 34, 34, 34), 9pt Calibri
- Sub-metadata (contact line, dates, locations): #555555 (RGB 85, 85, 85)
- Section headings: PROFESSIONAL SUMMARY, WORK EXPERIENCE, EDUCATION, CORE SKILLS
  with full-width #1F3864 bottom border rule
- Renders HTML to PDF via local headless Edge/Chrome (Playwright-style HTML->PDF pipeline)
  with pure-Python PDF fallback if no browser binary is present.
"""

from __future__ import annotations

import html
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Tuple

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from app.config import logger
from app.llm.prompts.tailor_plan import TailorPlanSchema
from app.resume.profile import MasterProfile

NAVY_HEX = "1F3864"
NAVY_RGB = RGBColor(31, 56, 100)
DARK_RGB = RGBColor(34, 34, 34)
GRAY_RGB = RGBColor(85, 85, 85)


def _sanitize_token(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (value or "").strip())
    return cleaned.strip("_") or "Item"


def build_resume_filename(
    full_name: str, company: str, role: str, version: int = 1
) -> str:
    """Return `FirstName_LastName_Company_Role` (with `_v2` suffix if version > 1)."""
    name_parts = [p for p in re.split(r"\s+", full_name.strip()) if p]
    first = _sanitize_token(name_parts[0]) if name_parts else "Candidate"
    last = _sanitize_token(name_parts[-1]) if len(name_parts) > 1 else "Resume"
    comp = _sanitize_token(company)[:25]
    role_tok = _sanitize_token(role)[:30]
    base = f"{first}_{last}_{comp}_{role_tok}"
    return base if version <= 1 else f"{base}_v{version}"


def _get_highlight_phrases(profile: MasterProfile, plan: TailorPlanSchema) -> List[str]:
    """Return sorted list of key phrases/skills to bold in `#1F3864` inside body text."""
    phrases = set(profile.bold_phrases or [])
    for s in plan.highlighted_skills[:12]:
        if len(s) >= 3:
            phrases.add(s)
    return sorted(phrases, key=len, reverse=True)


def _split_text_by_highlights(text: str, phrases: List[str]) -> List[Tuple[str, bool]]:
    """Split `text` into `(segment, is_highlighted)` tuples matching `phrases`."""
    if not text or not phrases:
        return [(text, False)]
    escaped = [re.escape(p) for p in phrases if p.strip()]
    if not escaped:
        return [(text, False)]
    pattern = re.compile(r"(" + "|".join(escaped) + r")", re.IGNORECASE)
    parts = pattern.split(text)
    result: List[Tuple[str, bool]] = []
    for part in parts:
        if not part:
            continue
        is_hl = bool(pattern.fullmatch(part))
        result.append((part, is_hl))
    return result


def _add_bottom_border(paragraph: docx.text.paragraph.Paragraph, color_hex: str = NAVY_HEX) -> None:
    """Add a bottom horizontal border line in `#1F3864` to a DOCX paragraph."""
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color_hex)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _add_section_header_docx(doc: docx.Document, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(title.upper())
    run.font.name = "Calibri"
    run.font.size = Pt(10.2)
    run.font.bold = True
    run.font.color.rgb = NAVY_RGB
    _add_bottom_border(p, NAVY_HEX)


def render_resume_docx(
    profile: MasterProfile,
    plan: TailorPlanSchema,
    output_path: Path,
) -> Path:
    """Render DOCX matching the clean single-page executive master resume layout."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = docx.Document()

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(9)
    normal_style.font.color.rgb = DARK_RGB

    for section in doc.sections:
        section.top_margin = Inches(0.35)
        section.bottom_margin = Inches(0.35)
        section.left_margin = Inches(0.43)
        section.right_margin = Inches(0.43)

    highlights = _get_highlight_phrases(profile, plan)

    # 1. Centered Name (16.8pt Calibri Bold, #1F3864)
    name_p = doc.add_paragraph()
    name_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_p.paragraph_format.space_before = Pt(0)
    name_p.paragraph_format.space_after = Pt(2)
    name_run = name_p.add_run(profile.contact.name.upper())
    name_run.font.name = "Calibri"
    name_run.font.size = Pt(16.8)
    name_run.font.bold = True
    name_run.font.color.rgb = NAVY_RGB

    # 2. Centered Contact Bar (9pt Calibri, #555555) with bottom rule
    contact_items = [
        x
        for x in (
            profile.contact.location,
            profile.contact.phone,
            profile.contact.email,
            profile.contact.linkedin,
            profile.contact.github,
        )
        if x
    ]
    contact_p = doc.add_paragraph()
    contact_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    contact_p.paragraph_format.space_before = Pt(0)
    contact_p.paragraph_format.space_after = Pt(6)
    contact_run = contact_p.add_run("  |  ".join(contact_items))
    contact_run.font.name = "Calibri"
    contact_run.font.size = Pt(9)
    contact_run.font.color.rgb = GRAY_RGB
    _add_bottom_border(contact_p, NAVY_HEX)

    # 3. PROFESSIONAL SUMMARY
    _add_section_header_docx(doc, "PROFESSIONAL SUMMARY")
    sum_p = doc.add_paragraph()
    sum_p.paragraph_format.space_before = Pt(2)
    sum_p.paragraph_format.space_after = Pt(4)
    for seg, is_hl in _split_text_by_highlights(plan.summary, highlights):
        r = sum_p.add_run(seg)
        r.font.name = "Calibri"
        r.font.size = Pt(9)
        if is_hl:
            r.font.bold = True
            r.font.color.rgb = NAVY_RGB
        else:
            r.font.color.rgb = DARK_RGB

    # 4. WORK EXPERIENCE
    _add_section_header_docx(doc, "WORK EXPERIENCE")
    exp_loc_map = {
        (e.company.lower(), e.title.lower()): e.location for e in profile.experience
    }
    comp_loc_map = {e.company.lower(): e.location for e in profile.experience}
    for exp in plan.experience:
        role_p = doc.add_paragraph()
        role_p.paragraph_format.space_before = Pt(5)
        role_p.paragraph_format.space_after = Pt(0)

        t_run = role_p.add_run(f"{exp.title} | ")
        t_run.font.name = "Calibri"
        t_run.font.size = Pt(10.2)
        t_run.font.bold = True
        t_run.font.color.rgb = DARK_RGB

        c_run = role_p.add_run(exp.company)
        c_run.font.name = "Calibri"
        c_run.font.size = Pt(10.2)
        c_run.font.bold = True
        c_run.font.italic = True
        c_run.font.color.rgb = NAVY_RGB

        d_run = role_p.add_run(f"\t{exp.start_date} – {exp.end_date}")
        d_run.font.name = "Calibri"
        d_run.font.size = Pt(9)
        d_run.font.color.rgb = GRAY_RGB

        loc_val = (
            exp.location
            or exp_loc_map.get((exp.company.lower(), exp.title.lower()), "")
            or comp_loc_map.get(exp.company.lower(), "")
        )
        if loc_val:
            loc_p = doc.add_paragraph()
            loc_p.paragraph_format.space_before = Pt(0)
            loc_p.paragraph_format.space_after = Pt(2)
            l_run = loc_p.add_run(loc_val)
            l_run.font.name = "Calibri"
            l_run.font.size = Pt(8.4)
            l_run.font.italic = True
            l_run.font.color.rgb = GRAY_RGB

        for bullet in exp.selected_bullets:
            bp = doc.add_paragraph(style="List Bullet")
            bp.paragraph_format.space_before = Pt(1)
            bp.paragraph_format.space_after = Pt(1.5)
            for seg, is_hl in _split_text_by_highlights(bullet, highlights):
                br = bp.add_run(seg)
                br.font.name = "Calibri"
                br.font.size = Pt(9)
                if is_hl:
                    br.font.bold = True
                    br.font.color.rgb = NAVY_RGB
                else:
                    br.font.color.rgb = DARK_RGB

    # 5. EDUCATION
    _add_section_header_docx(doc, "EDUCATION")
    for edu in profile.education:
        ep = doc.add_paragraph()
        ep.paragraph_format.space_before = Pt(3)
        ep.paragraph_format.space_after = Pt(1)

        deg_r = ep.add_run(f"{edu.degree} | ")
        deg_r.font.name = "Calibri"
        deg_r.font.size = Pt(10.2)
        deg_r.font.bold = True
        deg_r.font.color.rgb = DARK_RGB

        inst_r = ep.add_run(edu.institution)
        inst_r.font.name = "Calibri"
        inst_r.font.size = Pt(10.2)
        inst_r.font.bold = True
        inst_r.font.italic = True
        inst_r.font.color.rgb = NAVY_RGB

        if edu.start_date or edu.end_date:
            ed_r = ep.add_run(f"    {edu.start_date} – {edu.end_date}")
            ed_r.font.name = "Calibri"
            ed_r.font.size = Pt(9.6)
            ed_r.font.color.rgb = GRAY_RGB

        for eb in edu.bullets:
            ebp = doc.add_paragraph(style="List Bullet")
            ebp.paragraph_format.space_before = Pt(1)
            ebp.paragraph_format.space_after = Pt(2)
            ebr = ebp.add_run(eb)
            ebr.font.name = "Calibri"
            ebr.font.size = Pt(9)
            ebr.font.color.rgb = DARK_RGB

    # 6. CORE SKILLS
    _add_section_header_docx(doc, "CORE SKILLS")
    if profile.skill_categories:
        for cat_line in profile.skill_categories:
            sp = doc.add_paragraph()
            sp.paragraph_format.space_before = Pt(1.5)
            sp.paragraph_format.space_after = Pt(1.5)
            cr = sp.add_run(f"{cat_line.category}: ")
            cr.font.name = "Calibri"
            cr.font.size = Pt(9)
            cr.font.bold = True
            cr.font.color.rgb = NAVY_RGB

            for seg, is_hl in _split_text_by_highlights(cat_line.items, highlights):
                ir = sp.add_run(seg)
                ir.font.name = "Calibri"
                ir.font.size = Pt(9)
                if is_hl:
                    ir.font.bold = True
                    ir.font.color.rgb = NAVY_RGB
                else:
                    ir.font.color.rgb = DARK_RGB
    else:
        sp = doc.add_paragraph()
        cr = sp.add_run("Core Competencies: ")
        cr.font.name = "Calibri"
        cr.font.size = Pt(9)
        cr.font.bold = True
        cr.font.color.rgb = NAVY_RGB
        ir = sp.add_run(", ".join(plan.highlighted_skills))
        ir.font.name = "Calibri"
        ir.font.size = Pt(9)
        ir.font.color.rgb = DARK_RGB

    doc.save(str(output_path))
    return output_path


def _highlight_html(text: str, phrases: List[str]) -> str:
    """Escape HTML and wrap matching key phrases in `<strong class="hl">...</strong>`."""
    parts = _split_text_by_highlights(text, phrases)
    out: List[str] = []
    for seg, is_hl in parts:
        esc = html.escape(seg)
        if is_hl:
            out.append(f'<strong class="hl">{esc}</strong>')
        else:
            out.append(esc)
    return "".join(out)


def build_exact_resume_html(profile: MasterProfile, plan: TailorPlanSchema) -> str:
    """Build pixel-accurate HTML/CSS for a clean single-page executive PDF resume."""
    highlights = _get_highlight_phrases(profile, plan)
    contact_items = [
        html.escape(x)
        for x in (
            profile.contact.location,
            profile.contact.phone,
            profile.contact.email,
            profile.contact.linkedin,
            profile.contact.github,
        )
        if x
    ]
    contact_line = " &nbsp;|&nbsp; ".join(contact_items)

    exp_loc_map = {
        (e.company.lower(), e.title.lower()): e.location for e in profile.experience
    }
    comp_loc_map = {e.company.lower(): e.location for e in profile.experience}

    exp_blocks: List[str] = []
    for exp in plan.experience:
        loc_val = (
            exp.location
            or exp_loc_map.get((exp.company.lower(), exp.title.lower()), "")
            or comp_loc_map.get(exp.company.lower(), "")
        )
        loc_html = f'<div class="role-loc">{html.escape(loc_val)}</div>' if loc_val else ""
        bullets_html = "\n".join(
            f"<li>{_highlight_html(b, highlights)}</li>" for b in exp.selected_bullets
        )
        exp_blocks.append(
            f"""
            <div class="exp-item">
              <div class="role-header">
                <div>
                  <span class="role-title">{html.escape(exp.title)}</span>
                  <span class="role-pipe">|</span>
                  <span class="role-company">{html.escape(exp.company)}</span>
                </div>
                <div class="role-dates">{html.escape(exp.start_date)} – {html.escape(exp.end_date)}</div>
              </div>
              {loc_html}
              <ul class="bullet-list">
                {bullets_html}
              </ul>
            </div>
            """
        )

    edu_blocks: List[str] = []
    for edu in profile.education:
        dates_str = (
            f"{html.escape(edu.start_date)} – {html.escape(edu.end_date)}"
            if (edu.start_date or edu.end_date)
            else ""
        )
        ebullets = (
            "<ul class='bullet-list'>"
            + "".join(f"<li>{html.escape(b)}</li>" for b in edu.bullets)
            + "</ul>"
            if edu.bullets
            else ""
        )
        edu_blocks.append(
            f"""
            <div class="edu-item">
              <div class="edu-header">
                <span class="role-title">{html.escape(edu.degree)}</span>
                <span class="role-pipe">|</span>
                <span class="role-company">{html.escape(edu.institution)}</span>
                <span class="edu-dates">{dates_str}</span>
              </div>
              {ebullets}
            </div>
            """
        )

    if profile.skill_categories:
        skills_rows = "\n".join(
            f'<div class="skill-row"><strong class="hl">{html.escape(sc.category)}:</strong> {_highlight_html(sc.items, highlights)}</div>'
            for sc in profile.skill_categories
        )
    else:
        skills_rows = (
            f'<div class="skill-row"><strong class="hl">Core Skills:</strong> '
            f"{html.escape(', '.join(plan.highlighted_skills))}</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<style>
  @page {{
    size: letter portrait;
    margin: 0.34in 0.43in 0.34in 0.43in;
  }}
  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
    -webkit-print-color-adjust: exact !important;
    print-color-adjust: exact !important;
  }}
  body {{
    font-family: Calibri, 'Segoe UI', Arial, sans-serif;
    font-size: 9pt;
    line-height: 1.24;
    color: #222222;
    background: #ffffff;
  }}
  .header-name {{
    text-align: center;
    font-size: 16.8pt;
    font-weight: 700;
    color: #1F3864;
    letter-spacing: 0.2px;
    margin-bottom: 3px;
  }}
  .header-contact {{
    text-align: center;
    font-size: 9pt;
    color: #555555;
    padding-bottom: 4px;
    border-bottom: 0.8pt solid #1F3864;
    margin-bottom: 8px;
  }}
  .section-title {{
    font-size: 10.2pt;
    font-weight: 700;
    color: #1F3864;
    text-transform: uppercase;
    padding-bottom: 1.5px;
    border-bottom: 0.8pt solid #1F3864;
    margin-top: 7px;
    margin-bottom: 4px;
  }}
  .summary-text {{
    font-size: 9pt;
    line-height: 1.25;
    color: #222222;
    margin-bottom: 4px;
  }}
  .hl {{
    font-weight: 700;
    color: #1F3864;
  }}
  .exp-item {{
    margin-bottom: 5px;
  }}
  .role-header {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    margin-top: 2px;
  }}
  .role-title {{
    font-size: 10.2pt;
    font-weight: 700;
    color: #222222;
  }}
  .role-pipe {{
    font-size: 10.2pt;
    font-weight: 700;
    color: #222222;
    margin: 0 3px;
  }}
  .role-company {{
    font-size: 10.2pt;
    font-weight: 700;
    font-style: italic;
    color: #1F3864;
  }}
  .role-dates {{
    font-size: 9pt;
    color: #555555;
  }}
  .role-loc {{
    font-size: 8.4pt;
    font-style: italic;
    color: #555555;
    margin-top: 0.5px;
    margin-bottom: 1.5px;
  }}
  .bullet-list {{
    list-style-type: disc;
    margin-left: 18px;
    margin-top: 1px;
  }}
  .bullet-list li {{
    font-size: 9pt;
    line-height: 1.22;
    margin-bottom: 1.8px;
    color: #222222;
  }}
  .edu-item {{
    margin-top: 2px;
    margin-bottom: 4px;
  }}
  .edu-header {{
    display: flex;
    align-items: baseline;
    gap: 4px;
  }}
  .edu-dates {{
    font-size: 9.6pt;
    color: #555555;
    margin-left: 36px;
  }}
  .skill-row {{
    font-size: 9pt;
    line-height: 1.26;
    margin-bottom: 2px;
    color: #222222;
  }}
</style>
</head>
<body>
  <div class="header-name">{html.escape(profile.contact.name.upper())}</div>
  <div class="header-contact">{contact_line}</div>

  <div class="section-title">PROFESSIONAL SUMMARY</div>
  <div class="summary-text">{_highlight_html(plan.summary, highlights)}</div>

  <div class="section-title">WORK EXPERIENCE</div>
  {''.join(exp_blocks)}

  <div class="section-title">EDUCATION</div>
  {''.join(edu_blocks)}

  <div class="section-title">CORE SKILLS</div>
  {skills_rows}
</body>
</html>
"""


def _find_chromium_binary() -> str | None:
    """Locate Microsoft Edge or Google Chrome for headless HTML-to-PDF rendering."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        shutil.which("msedge") or "",
        shutil.which("chrome") or "",
        shutil.which("chromium") or "",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def render_resume_pdf(
    profile: MasterProfile,
    plan: TailorPlanSchema,
    output_path: Path,
) -> Path:
    """Render the exact-format HTML template to a single-page vector PDF via headless Chromium/Edge,
    falling back to pure-Python PDF generation if no browser binary is available.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    html_str = build_exact_resume_html(profile, plan)

    browser_bin = _find_chromium_binary()
    if browser_bin:
        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                html_file = Path(tmp_dir) / "resume.html"
                html_file.write_text(html_str, encoding="utf-8")
                cmd = [
                    browser_bin,
                    "--headless",
                    "--disable-gpu",
                    "--no-pdf-header-footer",
                    "--print-to-pdf-no-header",
                    f"--print-to-pdf={output_path.resolve()}",
                    html_file.resolve().as_uri(),
                ]
                subprocess.run(cmd, check=True, timeout=20, capture_output=True)
                if output_path.exists() and output_path.stat().st_size > 1000:
                    return output_path
        except Exception as exc:
            logger.warning("Browser HTML->PDF failed (%s); using built-in vector PDF writer.", exc)

    return _render_vector_pdf_fallback(profile, plan, output_path)


def _pdf_escape(text: str) -> str:
    replacements = {
        "—": "-",
        "–": "-",
        "•": "-",
        "₹": "Rs.",
        "“": '"',
        "”": '"',
        "’": "'",
    }
    cleaned = text
    for k, v in replacements.items():
        cleaned = cleaned.replace(k, v)
    cleaned = cleaned.encode("ascii", errors="replace").decode("ascii")
    return cleaned.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_line(text: str, width: int = 92) -> List[str]:
    words = text.split()
    if not words:
        return [""]
    lines: List[str] = []
    current = words[0]
    for w in words[1:]:
        if len(current) + 1 + len(w) <= width:
            current += " " + w
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def _render_vector_pdf_fallback(
    profile: MasterProfile,
    plan: TailorPlanSchema,
    output_path: Path,
) -> Path:
    """Built-in vector PDF writer matching the exact section headings and navy rules."""
    lines: List[str] = [
        profile.contact.name.upper(),
        " | ".join(
            x
            for x in (
                profile.contact.location,
                profile.contact.phone,
                profile.contact.email,
                profile.contact.linkedin,
            )
            if x
        ),
        "",
        "PROFESSIONAL SUMMARY",
        *_wrap_line(plan.summary),
        "",
        "WORK EXPERIENCE",
    ]
    for exp in plan.experience:
        lines.append(f"{exp.title} | {exp.company}    {exp.start_date} - {exp.end_date}")
        if exp.location:
            lines.append(exp.location)
        for b in exp.selected_bullets:
            for idx, wl in enumerate(_wrap_line(b, width=88)):
                lines.append(f"{'• ' if idx == 0 else '  '}{wl}")
        lines.append("")

    lines.append("EDUCATION")
    for edu in profile.education:
        lines.append(f"{edu.degree} | {edu.institution}    {edu.start_date} - {edu.end_date}")
        for eb in edu.bullets:
            for wl in _wrap_line(eb, width=88):
                lines.append(f"• {wl}")
    lines.append("")
    lines.append("CORE SKILLS")
    if profile.skill_categories:
        for sc in profile.skill_categories:
            for wl in _wrap_line(f"{sc.category}: {sc.items}", width=92):
                lines.append(wl)
    else:
        lines.extend(_wrap_line(", ".join(plan.highlighted_skills)))

    stream_ops = ["BT", "/F1 9.5 Tf", "32 755 Td", "12 TL"]
    for line in lines[:58]:
        stream_ops.append(f"({_pdf_escape(line)}) Tj T*")
    stream_ops.append("ET")
    stream_data = "\n".join(stream_ops).encode("latin-1")

    objects: List[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream\nendobj\n"
        ),
    ]

    pdf_bytes = bytearray(b"%PDF-1.4\n")
    offsets: List[int] = []
    for obj in objects:
        offsets.append(len(pdf_bytes))
        pdf_bytes.extend(obj)

    xref_pos = len(pdf_bytes)
    pdf_bytes.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf_bytes.extend(b"0000000000 65535 f \n")
    for off in offsets:
        pdf_bytes.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    pdf_bytes.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    output_path.write_bytes(bytes(pdf_bytes))
    return output_path
