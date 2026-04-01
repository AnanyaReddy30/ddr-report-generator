import streamlit as st
from groq import Groq
import fitz  # PyMuPDF
import json
import os
import base64
import io
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, black, white, grey
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image as RLImage, HRFlowable, PageBreak, KeepTogether
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from datetime import datetime
import tempfile

# ─── Page Config ────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="UrbanRoof DDR Generator",
    page_icon="🏠",
    layout="wide"
)

# ─── Styling ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        padding: 2rem;
        border-radius: 12px;
        margin-bottom: 2rem;
        text-align: center;
    }
    .main-header h1 { color: #f5a623; font-size: 2.2rem; margin: 0; }
    .main-header p  { color: #ccc; margin: 0.5rem 0 0; }
    .step-box {
        background: #fff8f0;
        border-left: 4px solid #f5a623;
        padding: 1rem 1.5rem;
        border-radius: 0 8px 8px 0;
        margin-bottom: 1rem;
        color: #1a1a2e !important;
    }
    .step-box * {
        color: #1a1a2e !important;
    }
    .status-success { color: #28a745; font-weight: bold; }
    .status-error   { color: #dc3545; font-weight: bold; }

    /* Fix upload box visibility */
    [data-testid="stFileUploader"] {
        background: #f0f4ff;
        border: 2px dashed #f5a623;
        border-radius: 10px;
        padding: 10px;
    }
    [data-testid="stFileUploader"] label {
        color: #1a1a2e !important;
        font-weight: bold !important;
        font-size: 15px !important;
    }
    [data-testid="stFileUploaderDropzone"] {
        background: #fff8f0 !important;
        border: 2px dashed #f5a623 !important;
    }
    [data-testid="stFileUploaderDropzone"] p {
        color: #333 !important;
        font-weight: 600 !important;
    }
    .step-box p, .step-box b {
        color: #1a1a2e !important;
    }
</style>
""", unsafe_allow_html=True)

# ─── Header ──────────────────────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
    <h1>🏠 UrbanRoof DDR Generator</h1>
    <p>AI-powered Detailed Diagnosis Report from Inspection + Thermal Data</p>
</div>
""", unsafe_allow_html=True)

# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Configuration")
    api_key = st.secrets.get("GROQ_API_KEY", st.text_input("Groq API Key", type="password"))
    if api_key:
        st.success("✅ API Key loaded")
    st.markdown("---")
    st.markdown("**How it works:**")
    st.markdown("1. Upload Inspection Report PDF")
    st.markdown("2. Upload Thermal Images PDF")
    st.markdown("3. Click Generate DDR")
    st.markdown("4. Download the final report")
    st.markdown("---")
    st.markdown("**Output Sections:**")
    for s in ["Property Issue Summary","Area-wise Observations",
              "Probable Root Cause","Severity Assessment",
              "Recommended Actions","Additional Notes",
              "Missing / Unclear Information"]:
        st.markdown(f"✅ {s}")

# ─── Helpers ─────────────────────────────────────────────────────────────────

def extract_pdf_content(pdf_bytes: bytes) -> dict:
    """Extract text and images from a PDF."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    result = {"text": "", "images": [], "page_count": len(doc)}

    for page_num, page in enumerate(doc):
        result["text"] += f"\n--- PAGE {page_num + 1} ---\n"
        result["text"] += page.get_text()

        for img_index, img in enumerate(page.get_images(full=True)):
            xref = img[0]
            try:
                base_img  = doc.extract_image(xref)
                img_bytes = base_img["image"]
                img_ext   = base_img["ext"]
                # Convert to PNG for consistency
                pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                buf = io.BytesIO()
                pil_img.save(buf, format="PNG")
                result["images"].append({
                    "page": page_num + 1,
                    "index": img_index,
                    "data": buf.getvalue(),
                    "ext": "png"
                })
            except Exception:
                pass

    doc.close()
    return result


def encode_image_for_claude(img_bytes: bytes) -> str:
    return base64.standard_b64encode(img_bytes).decode("utf-8")


def generate_ddr_with_claude(api_key: str,
                              inspection_text: str,
                              thermal_text: str,
                              inspection_images: list,
                              thermal_images: list) -> dict:
    """Call Groq to generate the structured DDR."""
    client = Groq(api_key=api_key)

    system_prompt = """You are an expert property inspector and technical report writer for UrbanRoof, 
a leading building diagnosis company. You generate professional Detailed Diagnosis Reports (DDR) 
from inspection data and thermal imaging data.

STRICT RULES:
- NEVER invent facts not present in the documents
- If information conflicts, mention the conflict explicitly
- If information is missing, write "Not Available"
- Use simple, client-friendly language
- Avoid unnecessary technical jargon
- Be precise with area names, flat numbers, and issue descriptions

You must respond with ONLY a valid JSON object, no markdown, no preamble."""

    user_prompt = f"""Analyze the following inspection report and thermal imaging data, then generate a complete DDR.

=== INSPECTION REPORT TEXT ===
{inspection_text[:6000]}

=== THERMAL IMAGING DATA ===
{thermal_text[:3000]}

Generate a DDR JSON with exactly this structure:
{{
  "property_info": {{
    "property_type": "string",
    "floors": "string",
    "inspection_date": "string",
    "inspected_by": "string",
    "address": "string",
    "inspection_score": "string"
  }},
  "property_issue_summary": {{
    "overview": "2-3 paragraph summary of all issues found",
    "total_issues": "number",
    "critical_issues": ["list of critical issues"],
    "flagged_areas": ["list of flagged areas"]
  }},
  "area_wise_observations": [
    {{
      "area_number": 1,
      "area_name": "Hall",
      "negative_side": {{
        "description": "What was observed on the impacted/negative side",
        "severity": "Low/Medium/High/Critical",
        "photo_references": ["Photo 1", "Photo 2"]
      }},
      "positive_side": {{
        "description": "Root source/exposed side observations",
        "photo_references": ["Photo 8", "Photo 9"]
      }},
      "thermal_data": {{
        "hotspot": "temperature or Not Available",
        "coldspot": "temperature or Not Available",
        "observation": "what thermal data reveals"
      }}
    }}
  ],
  "probable_root_causes": [
    {{
      "issue": "Issue name",
      "cause": "Detailed explanation of root cause",
      "affected_areas": ["list of areas"]
    }}
  ],
  "severity_assessment": [
    {{
      "area": "Area name",
      "issue": "Issue description",
      "severity": "Low/Medium/High/Critical",
      "reasoning": "Why this severity was assigned",
      "immediate_action_required": true
    }}
  ],
  "recommended_actions": [
    {{
      "priority": "Immediate/Short-term/Long-term",
      "action": "Action title",
      "description": "Detailed description of what needs to be done",
      "affected_areas": ["list of areas"]
    }}
  ],
  "additional_notes": [
    "Note 1",
    "Note 2"
  ],
  "missing_or_unclear_information": [
    {{
      "item": "What is missing or unclear",
      "impact": "How this affects the diagnosis"
    }}
  ],
  "checklist_summary": {{
    "wc_issues": ["list of WC checklist findings"],
    "external_wall_issues": ["list of external wall findings"],
    "overall_score": "score from report"
  }}
}}

Use the actual data from the documents. Map thermal readings to the correct areas based on temperature readings and descriptions."""

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        max_tokens=4000,
        temperature=0.1
    )

    raw = response.choices[0].message.content.strip()
    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    return json.loads(raw)


# ─── PDF Generation ───────────────────────────────────────────────────────────

ORANGE  = HexColor("#F5A623")
DARK    = HexColor("#1A1A2E")
LGREY   = HexColor("#F5F5F5")
MGREY   = HexColor("#CCCCCC")
RED     = HexColor("#DC3545")
GREEN   = HexColor("#28A745")
YELLOW  = HexColor("#FFC107")

def severity_color(severity: str) -> HexColor:
    s = severity.upper()
    if "CRITICAL" in s: return RED
    if "HIGH"     in s: return HexColor("#FF6B35")
    if "MEDIUM"   in s: return YELLOW
    return GREEN

def priority_color(priority: str) -> HexColor:
    p = priority.upper()
    if "IMMEDIATE" in p: return RED
    if "SHORT"     in p: return YELLOW
    return GREEN


def build_pdf(ddr: dict,
              inspection_images: list,
              thermal_images: list,
              output_path: str):
    """Generate the DDR PDF report."""
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=15*mm, leftMargin=15*mm,
        topMargin=20*mm,   bottomMargin=20*mm
    )

    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle("Title", parent=styles["Title"],
        fontSize=22, textColor=white, alignment=TA_CENTER, spaceAfter=4)
    subtitle_style = ParagraphStyle("Subtitle", parent=styles["Normal"],
        fontSize=11, textColor=HexColor("#DDDDDD"), alignment=TA_CENTER)
    h1 = ParagraphStyle("H1", parent=styles["Heading1"],
        fontSize=14, textColor=white, backColor=DARK,
        spaceAfter=6, spaceBefore=12,
        leftIndent=8, rightIndent=8, leading=20)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"],
        fontSize=12, textColor=DARK, spaceAfter=4, spaceBefore=8,
        borderPad=4)
    h3 = ParagraphStyle("H3", parent=styles["Heading3"],
        fontSize=10, textColor=ORANGE, spaceAfter=3, spaceBefore=6)
    body = ParagraphStyle("Body", parent=styles["Normal"],
        fontSize=9, leading=14, spaceAfter=4, textColor=HexColor("#333333"))
    label = ParagraphStyle("Label", parent=styles["Normal"],
        fontSize=8, textColor=HexColor("#666666"), spaceAfter=2)
    bold_body = ParagraphStyle("BoldBody", parent=body, fontName="Helvetica-Bold")

    story = []

    # ── Cover Page ──────────────────────────────────────────────────────────
    pi = ddr.get("property_info", {})

    cover_data = [
        [Paragraph("DETAILED DIAGNOSIS REPORT", title_style)],
        [Paragraph("UrbanRoof Private Limited", subtitle_style)],
        [Spacer(1, 6*mm)],
        [Paragraph(f"Property: {pi.get('address','Not Available')}", subtitle_style)],
        [Paragraph(f"Inspection Date: {pi.get('inspection_date','Not Available')}", subtitle_style)],
        [Paragraph(f"Inspected By: {pi.get('inspected_by','Not Available')}", subtitle_style)],
        [Paragraph(f"Generated: {datetime.now().strftime('%d %B %Y')}", subtitle_style)],
    ]
    cover_table = Table(cover_data, colWidths=[180*mm])
    cover_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), DARK),
        ("TOPPADDING",    (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("LEFTPADDING",   (0,0), (-1,-1), 12),
        ("RIGHTPADDING",  (0,0), (-1,-1), 12),
        ("ROUNDEDCORNERS", [8]),
    ]))
    story.append(cover_table)
    story.append(Spacer(1, 6*mm))

    # Property Info table
    info_rows = [
        ["Property Type", pi.get("property_type","N/A"),
         "Floors",        pi.get("floors","N/A")],
        ["Inspection Score", pi.get("inspection_score","N/A"),
         "Inspector",    pi.get("inspected_by","N/A")],
    ]
    info_table = Table(info_rows, colWidths=[40*mm, 50*mm, 40*mm, 50*mm])
    info_table.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (0,-1), DARK),
        ("BACKGROUND",    (2,0), (2,-1), DARK),
        ("TEXTCOLOR",     (0,0), (0,-1), white),
        ("TEXTCOLOR",     (2,0), (2,-1), white),
        ("FONTNAME",      (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE",      (0,0), (-1,-1), 8),
        ("GRID",          (0,0), (-1,-1), 0.5, MGREY),
        ("TOPPADDING",    (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("LEFTPADDING",   (0,0), (-1,-1), 6),
    ]))
    story.append(info_table)
    story.append(PageBreak())

    # ── Section 1: Property Issue Summary ──────────────────────────────────
    story.append(Paragraph("1. PROPERTY ISSUE SUMMARY", h1))
    story.append(Spacer(1, 3*mm))

    pis = ddr.get("property_issue_summary", {})
    story.append(Paragraph(pis.get("overview","Not Available"), body))
    story.append(Spacer(1, 3*mm))

    # Critical issues table
    critical = pis.get("critical_issues", [])
    if critical:
        story.append(Paragraph("Critical Issues Identified:", h3))
        for i, issue in enumerate(critical, 1):
            story.append(Paragraph(f"• {issue}", body))
    story.append(Spacer(1, 4*mm))

    # Flagged areas
    flagged = pis.get("flagged_areas", [])
    if flagged:
        story.append(Paragraph("Flagged Areas:", h3))
        flag_data = [["#", "Area"]] + [[str(i+1), a] for i, a in enumerate(flagged)]
        flag_table = Table(flag_data, colWidths=[15*mm, 165*mm])
        flag_table.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,0), ORANGE),
            ("TEXTCOLOR",     (0,0), (-1,0), white),
            ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
            ("FONTSIZE",      (0,0), (-1,-1), 8),
            ("GRID",          (0,0), (-1,-1), 0.5, MGREY),
            ("ROWBACKGROUNDS",(0,1), (-1,-1), [white, LGREY]),
            ("TOPPADDING",    (0,0), (-1,-1), 4),
            ("BOTTOMPADDING", (0,0), (-1,-1), 4),
            ("LEFTPADDING",   (0,0), (-1,-1), 6),
        ]))
        story.append(flag_table)

    story.append(PageBreak())

    # ── Section 2: Area-wise Observations ──────────────────────────────────
    story.append(Paragraph("2. AREA-WISE OBSERVATIONS", h1))
    story.append(Spacer(1, 3*mm))

    areas = ddr.get("area_wise_observations", [])
    # Map inspection images by page for placement
    insp_by_page = {}
    for img in inspection_images:
        insp_by_page.setdefault(img["page"], []).append(img)
    therm_by_page = {}
    for img in thermal_images:
        therm_by_page.setdefault(img["page"], []).append(img)

    for area in areas:
        area_num  = area.get("area_number", "")
        area_name = area.get("area_name", "Area")
        neg       = area.get("negative_side", {})
        pos       = area.get("positive_side", {})
        thermal   = area.get("thermal_data", {})

        story.append(Paragraph(f"Area {area_num}: {area_name}", h2))
        story.append(HRFlowable(width="100%", thickness=1, color=ORANGE))
        story.append(Spacer(1, 2*mm))

        # Two-column layout: neg side | pos side
        neg_content = [
            [Paragraph("NEGATIVE SIDE (Impacted Area)", bold_body)],
            [Paragraph(neg.get("description","Not Available"), body)],
            [Paragraph(f"Severity: {neg.get('severity','Unknown')}", 
                       ParagraphStyle("Sev", parent=bold_body,
                                      textColor=severity_color(neg.get("severity",""))))],
        ]
        pos_content = [
            [Paragraph("POSITIVE SIDE (Source Area)", bold_body)],
            [Paragraph(pos.get("description","Not Available"), body)],
        ]

        neg_table = Table(neg_content, colWidths=[85*mm])
        neg_table.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,0), HexColor("#FFF3E0")),
            ("GRID",          (0,0), (-1,-1), 0.5, MGREY),
            ("TOPPADDING",    (0,0), (-1,-1), 4),
            ("BOTTOMPADDING", (0,0), (-1,-1), 4),
            ("LEFTPADDING",   (0,0), (-1,-1), 6),
        ]))
        pos_table = Table(pos_content, colWidths=[85*mm])
        pos_table.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,0), HexColor("#E8F5E9")),
            ("GRID",          (0,0), (-1,-1), 0.5, MGREY),
            ("TOPPADDING",    (0,0), (-1,-1), 4),
            ("BOTTOMPADDING", (0,0), (-1,-1), 4),
            ("LEFTPADDING",   (0,0), (-1,-1), 6),
        ]))

        two_col = Table([[neg_table, pos_table]], colWidths=[88*mm, 88*mm])
        two_col.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),
                                      ("LEFTPADDING",(0,0),(-1,-1),0),
                                      ("RIGHTPADDING",(0,0),(-1,-1),4)]))
        story.append(two_col)
        story.append(Spacer(1, 3*mm))

        # Thermal data
        if thermal.get("hotspot") and thermal["hotspot"] != "Not Available":
            therm_data = [
                ["Thermal Reading", "Hotspot", "Coldspot", "Observation"],
                ["Values",
                 thermal.get("hotspot","N/A"),
                 thermal.get("coldspot","N/A"),
                 thermal.get("observation","N/A")]
            ]
            therm_table = Table(therm_data, colWidths=[35*mm, 30*mm, 30*mm, 85*mm])
            therm_table.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,0), DARK),
                ("TEXTCOLOR",     (0,0), (-1,0), white),
                ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
                ("FONTSIZE",      (0,0), (-1,-1), 8),
                ("GRID",          (0,0), (-1,-1), 0.5, MGREY),
                ("TOPPADDING",    (0,0), (-1,-1), 4),
                ("BOTTOMPADDING", (0,0), (-1,-1), 4),
                ("LEFTPADDING",   (0,0), (-1,-1), 6),
            ]))
            story.append(therm_table)
            story.append(Spacer(1, 3*mm))

        # Embed relevant photos (2 per area from inspection)
        page_num = area_num  # approximate mapping
        imgs_for_area = inspection_images[
            max(0,(area_num-1)*3) : area_num*3
        ] if inspection_images else []

        if imgs_for_area:
            story.append(Paragraph("Site Photographs:", label))
            img_row = []
            for img_data in imgs_for_area[:3]:
                try:
                    pil = Image.open(io.BytesIO(img_data["data"]))
                    pil.thumbnail((200, 150))
                    buf = io.BytesIO()
                    pil.save(buf, format="PNG")
                    buf.seek(0)
                    img_row.append(RLImage(buf, width=55*mm, height=42*mm))
                except Exception:
                    img_row.append(Paragraph("Image N/A", label))

            while len(img_row) < 3:
                img_row.append(Spacer(55*mm, 42*mm))

            img_table = Table([img_row], colWidths=[60*mm, 60*mm, 60*mm])
            img_table.setStyle(TableStyle([
                ("VALIGN", (0,0),(-1,-1),"MIDDLE"),
                ("ALIGN",  (0,0),(-1,-1),"CENTER"),
                ("BOX",    (0,0),(-1,-1), 0.5, MGREY),
                ("INNERGRID",(0,0),(-1,-1),0.5,MGREY),
            ]))
            story.append(img_table)

        # Thermal images for area
        therm_imgs = thermal_images[
            max(0,(area_num-1)*2) : area_num*2
        ] if thermal_images else []

        if therm_imgs:
            story.append(Spacer(1, 2*mm))
            story.append(Paragraph("Thermal Images:", label))
            t_row = []
            for img_data in therm_imgs[:2]:
                try:
                    pil = Image.open(io.BytesIO(img_data["data"]))
                    pil.thumbnail((200,150))
                    buf = io.BytesIO()
                    pil.save(buf, format="PNG")
                    buf.seek(0)
                    t_row.append(RLImage(buf, width=80*mm, height=60*mm))
                except Exception:
                    t_row.append(Paragraph("Image N/A", label))

            while len(t_row) < 2:
                t_row.append(Spacer(80*mm, 60*mm))

            t_table = Table([t_row], colWidths=[91*mm, 91*mm])
            t_table.setStyle(TableStyle([
                ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
                ("ALIGN",(0,0),(-1,-1),"CENTER"),
                ("BOX",(0,0),(-1,-1),0.5,MGREY),
                ("INNERGRID",(0,0),(-1,-1),0.5,MGREY),
            ]))
            story.append(t_table)

        story.append(Spacer(1, 6*mm))

    story.append(PageBreak())

    # ── Section 3: Root Cause ────────────────────────────────────────────────
    story.append(Paragraph("3. PROBABLE ROOT CAUSE", h1))
    story.append(Spacer(1, 3*mm))

    for i, rc in enumerate(ddr.get("probable_root_causes", []), 1):
        story.append(Paragraph(f"{i}. {rc.get('issue','')}", h3))
        story.append(Paragraph(rc.get("cause","Not Available"), body))
        affected = rc.get("affected_areas", [])
        if affected:
            story.append(Paragraph(f"Affected Areas: {', '.join(affected)}", label))
        story.append(Spacer(1, 3*mm))

    story.append(PageBreak())

    # ── Section 4: Severity Assessment ──────────────────────────────────────
    story.append(Paragraph("4. SEVERITY ASSESSMENT", h1))
    story.append(Spacer(1, 3*mm))

    sev_header = ["Area", "Issue", "Severity", "Immediate Action", "Reasoning"]
    sev_rows   = [sev_header]
    for sa in ddr.get("severity_assessment", []):
        sev_rows.append([
            sa.get("area",""),
            sa.get("issue",""),
            sa.get("severity",""),
            "YES" if sa.get("immediate_action_required") else "NO",
            sa.get("reasoning","")
        ])

    if len(sev_rows) > 1:
        sev_table = Table(sev_rows, colWidths=[30*mm, 45*mm, 22*mm, 22*mm, 61*mm])
        sev_style = TableStyle([
            ("BACKGROUND",    (0,0), (-1,0), DARK),
            ("TEXTCOLOR",     (0,0), (-1,0), white),
            ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
            ("FONTSIZE",      (0,0), (-1,-1), 7.5),
            ("GRID",          (0,0), (-1,-1), 0.5, MGREY),
            ("ROWBACKGROUNDS",(0,1), (-1,-1), [white, LGREY]),
            ("VALIGN",        (0,0), (-1,-1), "TOP"),
            ("TOPPADDING",    (0,0), (-1,-1), 4),
            ("BOTTOMPADDING", (0,0), (-1,-1), 4),
            ("LEFTPADDING",   (0,0), (-1,-1), 5),
            ("WORDWRAP",      (0,0), (-1,-1), True),
        ])
        # Color severity cells
        for row_i, sa in enumerate(ddr.get("severity_assessment", []), 1):
            color = severity_color(sa.get("severity",""))
            sev_style.add("BACKGROUND", (2, row_i), (2, row_i), color)
            sev_style.add("TEXTCOLOR",  (2, row_i), (2, row_i), white)
            ia_color = RED if sa.get("immediate_action_required") else GREEN
            sev_style.add("BACKGROUND", (3, row_i), (3, row_i), ia_color)
            sev_style.add("TEXTCOLOR",  (3, row_i), (3, row_i), white)

        sev_table.setStyle(sev_style)
        story.append(sev_table)

    story.append(PageBreak())

    # ── Section 5: Recommended Actions ──────────────────────────────────────
    story.append(Paragraph("5. RECOMMENDED ACTIONS", h1))
    story.append(Spacer(1, 3*mm))

    for i, action in enumerate(ddr.get("recommended_actions", []), 1):
        priority = action.get("priority","")
        p_color  = priority_color(priority)

        # Priority badge
        badge_data = [[Paragraph(f"  {priority.upper()}  ",
                                  ParagraphStyle("Badge",parent=body,
                                                 textColor=white,fontName="Helvetica-Bold"))]]
        badge = Table(badge_data)
        badge.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),p_color),
                                    ("TOPPADDING",(0,0),(-1,-1),2),
                                    ("BOTTOMPADDING",(0,0),(-1,-1),2)]))

        story.append(Paragraph(f"Action {i}: {action.get('action','')}", h3))
        story.append(badge)
        story.append(Spacer(1, 2*mm))
        story.append(Paragraph(action.get("description","Not Available"), body))
        affected = action.get("affected_areas",[])
        if affected:
            story.append(Paragraph(f"Applies to: {', '.join(affected)}", label))
        story.append(Spacer(1, 4*mm))

    story.append(PageBreak())

    # ── Section 6: Additional Notes ──────────────────────────────────────────
    story.append(Paragraph("6. ADDITIONAL NOTES", h1))
    story.append(Spacer(1, 3*mm))
    for note in ddr.get("additional_notes", []):
        story.append(Paragraph(f"• {note}", body))
    story.append(Spacer(1, 4*mm))

    # ── Section 7: Missing / Unclear Information ──────────────────────────────
    story.append(Paragraph("7. MISSING OR UNCLEAR INFORMATION", h1))
    story.append(Spacer(1, 3*mm))

    missing = ddr.get("missing_or_unclear_information", [])
    if missing:
        miss_data = [["Item", "Impact"]]
        for m in missing:
            miss_data.append([m.get("item",""), m.get("impact","")])
        miss_table = Table(miss_data, colWidths=[80*mm, 100*mm])
        miss_table.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,0), DARK),
            ("TEXTCOLOR",     (0,0), (-1,0), white),
            ("FONTNAME",      (0,0), (-1,0), "Helvetica-Bold"),
            ("FONTSIZE",      (0,0), (-1,-1), 8),
            ("GRID",          (0,0), (-1,-1), 0.5, MGREY),
            ("ROWBACKGROUNDS",(0,1), (-1,-1), [white, HexColor("#FFF8E1")]),
            ("TOPPADDING",    (0,0), (-1,-1), 5),
            ("BOTTOMPADDING", (0,0), (-1,-1), 5),
            ("LEFTPADDING",   (0,0), (-1,-1), 6),
            ("VALIGN",        (0,0), (-1,-1), "TOP"),
        ]))
        story.append(miss_table)
    else:
        story.append(Paragraph("No missing or unclear information identified.", body))

    story.append(Spacer(1, 8*mm))

    # ── Footer disclaimer ─────────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=1, color=ORANGE))
    story.append(Spacer(1, 3*mm))
    disclaimer = """<i>This report is prepared by UrbanRoof Private Limited based on visual and thermal inspection data. 
    This is not a code compliance inspection. Findings are based on conditions observed at the time of inspection. 
    UrbanRoof recommends engaging a qualified structural engineer for structural issues noted herein.</i>"""
    story.append(Paragraph(disclaimer,
                            ParagraphStyle("Disclaimer", parent=body,
                                           fontSize=7, textColor=HexColor("#888888"))))

    doc.build(story)


# ─── Main App ─────────────────────────────────────────────────────────────────

col1, col2 = st.columns(2)

with col1:
    st.markdown('<div class="step-box"><b>Step 1:</b> Upload Inspection Report PDF</div>',
                unsafe_allow_html=True)
    inspection_file = st.file_uploader("Inspection Report", type=["pdf"],
                                        label_visibility="collapsed")

with col2:
    st.markdown('<div class="step-box"><b>Step 2:</b> Upload Thermal Images PDF</div>',
                unsafe_allow_html=True)
    thermal_file = st.file_uploader("Thermal Images", type=["pdf"],
                                     label_visibility="collapsed")

st.markdown("---")

if inspection_file and thermal_file:
    st.success(f"✅ Inspection Report: **{inspection_file.name}** ({inspection_file.size//1024} KB)")
    st.success(f"✅ Thermal Images: **{thermal_file.name}** ({thermal_file.size//1024} KB)")

    if st.button("🚀 Generate DDR Report", type="primary", use_container_width=True):
        if not api_key:
            st.error("❌ Please enter your Anthropic API key in the sidebar.")
            st.stop()

        progress = st.progress(0)
        status   = st.empty()

        try:
            # Step 1: Extract PDFs
            status.info("📄 Extracting content from Inspection Report...")
            progress.progress(15)
            inspection_content = extract_pdf_content(inspection_file.read())
            st.write(f"  → Extracted {len(inspection_content['images'])} images, "
                     f"{len(inspection_content['text'])} characters of text")

            status.info("🌡️ Extracting content from Thermal Images...")
            progress.progress(30)
            thermal_content = extract_pdf_content(thermal_file.read())
            st.write(f"  → Extracted {len(thermal_content['images'])} thermal images, "
                     f"{len(thermal_content['text'])} characters of text")

            # Step 2: Generate DDR
            status.info("🤖 Analysing data with Claude AI — this may take 30-60 seconds...")
            progress.progress(50)
            ddr_data = generate_ddr_with_claude(
                api_key,
                inspection_content["text"],
                thermal_content["text"],
                inspection_content["images"],
                thermal_content["images"]
            )
            st.write("  → DDR structure generated successfully")

            # Step 3: Build PDF
            status.info("📝 Building professional PDF report...")
            progress.progress(75)
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp_path = tmp.name

            build_pdf(
                ddr_data,
                inspection_content["images"],
                thermal_content["images"],
                tmp_path
            )

            progress.progress(100)
            status.success("✅ DDR Report generated successfully!")

            # Show preview of what was generated
            with st.expander("📋 View Report Summary", expanded=True):
                pi  = ddr_data.get("property_info",{})
                pis = ddr_data.get("property_issue_summary",{})

                col_a, col_b, col_c = st.columns(3)
                with col_a:
                    st.metric("Total Issues",
                              pis.get("total_issues","N/A"))
                with col_b:
                    st.metric("Areas Inspected",
                              len(ddr_data.get("area_wise_observations",[])))
                with col_c:
                    st.metric("Recommended Actions",
                              len(ddr_data.get("recommended_actions",[])))

                st.markdown("**Overview:**")
                st.write(pis.get("overview",""))

                st.markdown("**Critical Issues:**")
                for issue in pis.get("critical_issues",[]):
                    st.markdown(f"🔴 {issue}")

            # Download button
            with open(tmp_path, "rb") as f:
                pdf_bytes = f.read()

            st.download_button(
                label="⬇️ Download DDR Report (PDF)",
                data=pdf_bytes,
                file_name=f"DDR_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
                mime="application/pdf",
                use_container_width=True,
                type="primary"
            )

            os.unlink(tmp_path)

        except json.JSONDecodeError as e:
            st.error(f"❌ Failed to parse AI response as JSON: {e}")
        except anthropic.AuthenticationError:
            st.error("❌ Invalid API key. Please check your Anthropic API key.")
        except Exception as e:
            st.error(f"❌ Error: {str(e)}")
            st.exception(e)

else:
    st.info("👆 Please upload both PDFs to get started.")

# ─── Footer ───────────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown("<center><small>Built for UrbanRoof | AI-Powered DDR Generator</small></center>", unsafe_allow_html=True)
