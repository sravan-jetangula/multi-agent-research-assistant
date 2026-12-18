import json
import os
import re
from datetime import datetime
from io import BytesIO

import streamlit as st
from groq import Groq
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, KeepTogether,
    HRFlowable
)

MODEL_DEFAULT = "openai/gpt-oss-20b"
MAX_SECTION_CHARS = 9000

st.set_page_config(page_title="Research Studio", page_icon="📚", layout="wide")
st.title("📚 AI Research Studio")
st.caption("Generate detailed research reports and presentation decks from your research question.")

api_key = os.getenv("GROQ_API_KEY")
if not api_key:
    try:
        api_key = st.secrets.get("GROQ_API_KEY")
    except Exception:
        api_key = None
if not api_key:
    st.error("Groq API key is missing. Add GROQ_API_KEY to Streamlit Cloud secrets.")
    st.stop()

client = Groq(api_key=api_key, timeout=120.0, max_retries=2)
MODEL = (os.getenv("GROQ_MODEL") or MODEL_DEFAULT).strip() or MODEL_DEFAULT


def call_model(messages, max_tokens=2200, temperature=0.25):
    """Call Groq and transparently fall back if a configured model has been retired."""
    try:
        response = client.chat.completions.create(
            model=MODEL, messages=messages, temperature=temperature,
            max_completion_tokens=max_tokens,
        )
    except Exception as exc:
        if exc.__class__.__name__ != "NotFoundError" or MODEL == MODEL_DEFAULT:
            raise
        response = client.chat.completions.create(
            model=MODEL_DEFAULT, messages=messages, temperature=temperature,
            max_completion_tokens=max_tokens,
        )
    choices = getattr(response, "choices", None) or []
    if not choices:
        raise RuntimeError("The AI provider returned no completion choices.")
    content = choices[0].message.content
    if isinstance(content, list):
        content = "\n".join(
            item.get("text", "") if isinstance(item, dict) else getattr(item, "text", "")
            for item in content
        )
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("The AI provider returned an empty response. Please retry.")
    return content.strip()


def extract_json(text):
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip(), flags=re.I)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("The model did not return valid JSON.")
    return json.loads(text[start:end + 1])


def create_research_report(question, depth):
    plan_text = call_model([
        {"role": "system", "content": (
            "You are a meticulous research director. Build a research plan, not the report. "
            "Return valid JSON only: {\"title\": string, \"executive_focus\": string, "
            "\"sections\": [\"section heading\", ...]}. Include 5 to 7 specific, non-overlapping "
            "sections suited to the question. Cover context, mechanisms or comparison, practical "
            "implications, risks/limitations, and outlook where relevant. Do not invent sources."
        )},
        {"role": "user", "content": f"Research question: {question}\nDesired depth: {depth}"},
    ], max_tokens=900)
    plan = extract_json(plan_text)
    title = str(plan.get("title") or question).strip()
    sections = plan.get("sections")
    if not isinstance(sections, list) or len(sections) < 3:
        raise RuntimeError("The research plan was incomplete. Please run the question again.")
    sections = [str(s).strip() for s in sections if str(s).strip()][:7]

    completed = []
    progress = st.progress(0, text="Planning the research...")
    status = st.empty()
    for index, heading in enumerate(sections):
        status.write(f"Researching section {index + 1} of {len(sections)}: **{heading}**")
        section = call_model([
            {"role": "system", "content": (
                "You are an expert research analyst writing one substantial section of a larger report. "
                "Write specific, logically developed prose with explanatory detail, concrete examples, "
                "comparisons, and implications. Define technical terms. Avoid filler and repetition. "
                "Do not fabricate statistics, named studies, quotations, URLs, or citations. If a fact "
                "is uncertain or may have changed, clearly qualify it. Do not write an introduction or "
                "conclusion unless the heading asks for it. Use useful subheadings and bullets sparingly."
            )},
            {"role": "user", "content": (
                f"Research question: {question}\nReport title: {title}\n"
                f"Executive focus: {plan.get('executive_focus', '')}\n"
                f"Section {index + 1}: {heading}\n"
                f"Depth: {depth}. Write a substantive section, not a short summary. "
                "Target approximately 350-500 words when the topic warrants it. "
                "Avoid repeating earlier sections.\n"
                + ("Prior sections for context (do not repeat):\n" + "\n".join(
                    f"{h}: {body[:900]}" for h, body in completed
                ) if completed else "")
            )},
        ], max_tokens=1800)
        if len(section) < 250:
            raise RuntimeError(f"The section '{heading}' was too short to form a useful report. Please retry.")
        completed.append((heading, section))
        progress.progress((index + 1) / (len(sections) + 1), text=f"Completed {index + 1}/{len(sections)} sections")

    draft = "\n\n".join(f"## {heading}\n\n{body}" for heading, body in completed)
    status.write("Reviewing the full report for gaps, consistency, and clarity...")
    reviewed = call_model([
        {"role": "system", "content": (
            "You are a senior editor and factuality reviewer. Improve the supplied research report "
            "without changing its subject. Strengthen reasoning, transitions, specificity, and clarity; "
            "remove repetition and unsupported precision; add missing explanation where possible. "
            "Preserve useful detail and all section headings. Do not invent sources, citations, data, "
            "or claims. Output the complete revised report in Markdown, starting with '# ' title, "
            "then an Executive Summary, the detailed sections, a Limitations and Uncertainty section, "
            "and a Conclusion. Add a short 'Research note' stating that no live web-source verification "
            "was performed if none was supplied."
        )},
        {"role": "user", "content": (
            f"Title: {title}\nQuestion: {question}\nExecutive focus: {plan.get('executive_focus', '')}\n"
            f"Draft sections:\n{draft}\n\nProduce a complete, coherent report with substantial detail."
        )},
    ], max_tokens=4200, temperature=0.2)
    progress.progress(1.0, text="Report complete")
    status.empty()
    progress.empty()
    if len(reviewed) < 1400:
        raise RuntimeError("The final report was unexpectedly short. Please retry generation.")
    return reviewed


def markdown_blocks(markdown):
    """Convert simple Markdown into reportlab flowables without losing paragraphs."""
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold",
                              fontSize=23, leading=28, textColor=colors.HexColor("#17365D"),
                              alignment=TA_CENTER, spaceAfter=12))
    styles.add(ParagraphStyle(name="H1Custom", parent=styles["Heading1"], fontSize=16, leading=20,
                              textColor=colors.HexColor("#17365D"), spaceBefore=16, spaceAfter=8))
    styles.add(ParagraphStyle(name="H2Custom", parent=styles["Heading2"], fontSize=12, leading=15,
                              textColor=colors.HexColor("#276678"), spaceBefore=11, spaceAfter=5))
    styles.add(ParagraphStyle(name="BodyCustom", parent=styles["BodyText"], fontSize=9.5,
                              leading=14, spaceAfter=7, textColor=colors.HexColor("#263238")))
    styles.add(ParagraphStyle(name="BulletCustom", parent=styles["BodyText"], fontSize=9.2,
                              leading=13, leftIndent=14, firstLineIndent=-8, spaceAfter=4))
    flow = []
    lines = markdown.replace("\r", "").splitlines()
    first_title = True
    paragraph = []

    def flush():
        if paragraph:
            raw = " ".join(p.strip() for p in paragraph)
            raw = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", raw)
            raw = re.sub(r"\*(.*?)\*", r"<i>\1</i>", raw)
            raw = re.sub(r"`(.*?)`", r"<font name='Courier'>\1</font>", raw)
            flow.append(Paragraph(raw, styles["BodyCustom"]))
            paragraph.clear()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush()
        elif stripped.startswith("# "):
            flush()
            if first_title:
                flow.extend([Spacer(1, 28 * mm), Paragraph(stripped[2:], styles["ReportTitle"]),
                             Spacer(1, 4 * mm),
                             HRFlowable(width="55%", thickness=1.2, color=colors.HexColor("#276678"),
                                        hAlign="CENTER"), Spacer(1, 12 * mm)])
                first_title = False
            else:
                flow.append(Paragraph(stripped[2:], styles["H1Custom"]))
        elif stripped.startswith("## "):
            flush()
            flow.append(Paragraph(stripped[3:], styles["H1Custom"]))
        elif stripped.startswith("### "):
            flush()
            flow.append(Paragraph(stripped[4:], styles["H2Custom"]))
        elif re.match(r"^[-*]\s+", stripped):
            flush()
            item = re.sub(r"^[-*]\s+", "", stripped)
            item = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", item)
            flow.append(Paragraph("• " + item, styles["BulletCustom"]))
        elif re.match(r"^\d+[.)]\s+", stripped):
            flush()
            flow.append(Paragraph(stripped, styles["BulletCustom"]))
        else:
            paragraph.append(stripped)
    flush()
    return flow


def build_pdf(report, question):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=20*mm, leftMargin=20*mm,
                            topMargin=19*mm, bottomMargin=18*mm,
                            title=question[:150], author="AI Research Studio")
    story = markdown_blocks(report)
    generated = datetime.now().strftime("%d %B %Y")
    story.insert(0, Paragraph(f"<font color='#607D8B'>Generated {generated}</font>",
                              ParagraphStyle("date", parent=getSampleStyleSheet()["Normal"],
                                             alignment=TA_CENTER, fontSize=9, spaceAfter=8)))
    def footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D9E2F0"))
        canvas.line(20*mm, 13*mm, 190*mm, 13*mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#607D8B"))
        canvas.drawString(20*mm, 8*mm, "AI Research Studio | Verify important claims independently")
        canvas.drawRightString(190*mm, 8*mm, f"Page {document.page}")
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    return buffer.getvalue()


def extract_sections(report):
    sections = []
    current = ("Overview", [])
    for line in report.splitlines():
        if line.startswith("#"):
            if current[1]:
                sections.append((current[0], "\n".join(current[1]).strip()))
            current = (line.lstrip("# ").strip(), [])
        elif line.strip():
            current[1].append(line.strip())
    if current[1]:
        sections.append((current[0], "\n".join(current[1]).strip()))
    return [(h, body) for h, body in sections if body]


def build_pptx(report, question):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    navy = RGBColor(23, 54, 93)
    teal = RGBColor(39, 102, 120)
    dark = RGBColor(42, 52, 62)

    def textbox(slide, left, top, width, height, text, size, color, bold=False):
        shape = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        tf = shape.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.08)
        tf.margin_right = Inches(0.08)
        tf.margin_top = Inches(0.04)
        p = tf.paragraphs[0]
        p.text = text
        p.font.name = "Aptos"
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = color
        return shape

    def add_footer(slide, number):
        textbox(slide, 0.55, 7.12, 11.9, 0.2, "AI Research Studio  •  Research draft; verify important claims", 8, teal)
        textbox(slide, 12.35, 7.1, 0.4, 0.2, str(number), 8, teal)

    # Title slide
    slide = prs.slides.add_slide(blank)
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = navy
    textbox(slide, 0.9, 1.55, 11.5, 2.0, question, 30, RGBColor(255,255,255), True)
    textbox(slide, 0.95, 4.15, 10.8, 0.7, "Research Presentation", 20, RGBColor(190,224,230))
    textbox(slide, 0.95, 6.35, 10.8, 0.35, datetime.now().strftime("%d %B %Y"), 11, RGBColor(220,230,240))

    sections = extract_sections(report)
    # Prefer meaningful report sections; skip metadata-like short sections.
    content_sections = [(h, b) for h, b in sections if len(b) > 80 and h.lower() not in ("research note",)]
    slide_no = 2
    for heading, body in content_sections:
        chunks = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", body))
        bullets, current = [], ""
        for sentence in chunks:
            if not sentence:
                continue
            if len(current) + len(sentence) > 230 and current:
                bullets.append(current.strip())
                current = sentence
            else:
                current = (current + " " + sentence).strip()
        if current:
            bullets.append(current)
        if not bullets:
            continue
        # Two to four readable points per slide; split long sections across slides.
        for start in range(0, len(bullets), 4):
            group = bullets[start:start+4]
            slide = prs.slides.add_slide(blank)
            slide.background.fill.solid()
            slide.background.fill.fore_color.rgb = RGBColor(248,250,252)
            textbox(slide, 0.65, 0.42, 12.0, 0.65, heading, 24, navy, True)
            textbox(slide, 0.68, 1.08, 11.8, 0.25, "KEY ANALYSIS" if start == 0 else "CONTINUED ANALYSIS", 9, teal, True)
            y = 1.65
            for bullet in group:
                shape = slide.shapes.add_textbox(Inches(0.82), Inches(y), Inches(11.65), Inches(1.05))
                tf = shape.text_frame
                tf.word_wrap = True
                tf.margin_left = Inches(0.12)
                tf.vertical_anchor = MSO_ANCHOR.MIDDLE
                p = tf.paragraphs[0]
                p.text = bullet
                p.font.name = "Aptos"
                p.font.size = Pt(17 if len(group) <= 3 else 15)
                p.font.color.rgb = dark
                p.space_after = Pt(8)
                y += 1.22
            add_footer(slide, slide_no)
            slide_no += 1

    # Closing slide with conclusions/research note if present.
    closing = next((b for h, b in sections if "conclusion" in h.lower()), "")
    if not closing and content_sections:
        closing = content_sections[-1][1]
    slide = prs.slides.add_slide(blank)
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = navy
    textbox(slide, 0.8, 0.8, 11.5, 0.7, "Conclusion & Takeaways", 27, RGBColor(255,255,255), True)
    textbox(slide, 0.9, 1.8, 11.4, 4.5, closing[:1600], 18, RGBColor(235,242,248))
    add_footer(slide, slide_no)
    output = BytesIO()
    prs.save(output)
    output.seek(0)
    return output.getvalue()


with st.form("research_form"):
    query = st.text_area("What do you want to research?", height=110,
                         placeholder="Example: Compare the leading approaches to using AI in healthcare, including benefits, limitations, costs, and future opportunities.")
    depth = st.select_slider("Report depth", options=["Standard", "Detailed", "Comprehensive"], value="Detailed")
    submitted = st.form_submit_button("Generate Research Report", type="primary")

if submitted:
    if not query.strip():
        st.warning("Please enter a research question.")
    else:
        try:
            with st.spinner("Building your research report in stages..."):
                report = create_research_report(query.strip(), depth)
            st.session_state["research_report"] = report
            st.session_state["research_question"] = query.strip()
            st.success("Your research report is ready.")
        except Exception as exc:
            kind = exc.__class__.__name__
            if kind == "AuthenticationError":
                message = "Groq rejected the API key. Update GROQ_API_KEY in Streamlit Cloud secrets."
            elif kind == "RateLimitError":
                message = "Groq rate limit or quota reached. Wait briefly and retry."
            elif kind == "APIConnectionError":
                message = "Could not connect to Groq. Check the network connection and retry."
            else:
                message = f"Report generation failed ({kind}): {exc}"
            st.error(message)

if st.session_state.get("research_report"):
    report = st.session_state["research_report"]
    question = st.session_state["research_question"]
    st.divider()
    st.subheader("📄 Complete Research Report")
    st.markdown(report)
    left, right = st.columns(2)
    with left:
        try:
            pdf_bytes = build_pdf(report, question)
            st.download_button("⬇️ Download professionally formatted PDF", pdf_bytes,
                               file_name="research_report.pdf", mime="application/pdf",
                               use_container_width=True)
        except Exception as exc:
            st.error(f"PDF creation failed: {exc}")
    with right:
        try:
            pptx_bytes = build_pptx(report, question)
            st.download_button("⬇️ Download PowerPoint presentation", pptx_bytes,
                               file_name="research_presentation.pptx",
                               mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                               use_container_width=True)
        except Exception as exc:
            st.error(f"PowerPoint creation failed: {exc}")
    st.download_button("⬇️ Download Markdown source", report.encode("utf-8"),
                       file_name="research_report.md", mime="text/markdown")
