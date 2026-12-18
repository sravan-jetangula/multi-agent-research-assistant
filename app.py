import os
import re
import unicodedata

import streamlit as st
from groq import Groq
from fpdf import FPDF

# ---------------- CONFIG ----------------
st.set_page_config(
    page_title="Multi-Agent Research Assistant",
    layout="wide"
)

st.title("🤖 Multi-Agent Research Assistant")
st.caption("Powered by Groq LLM")

# ---------------- GROQ CLIENT ----------------
api_key = os.getenv("GROQ_API_KEY")
if not api_key:
    try:
        api_key = st.secrets.get("GROQ_API_KEY")
    except Exception:
        api_key = None

if not api_key:
    st.error("Groq API key is missing. Add GROQ_API_KEY to Streamlit Cloud secrets.")
    st.stop()

client = Groq(api_key=api_key, timeout=60.0, max_retries=2)

# ---------------- INPUT ----------------
query = st.text_input(
    "Enter your research question:",
    placeholder="Compare Dell and ASUS laptops"
)

# ---------------- HELPERS ----------------
def clean_text(text: str) -> str:
    """Keep report text readable in the PDF and normalize unsupported punctuation."""
    replacements = {
        "—": "-", "–": "-", "’": "'", "‘": "'",
        "“": '"', "”": '"', "•": "-", "→": "->",
        "←": "<-", "…": "...", "\u00a0": " ",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def find_unicode_font():
    """Find a Unicode TrueType font so PDF text is embedded, not replaced by dots."""
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
    ]
    for path in candidates:
        if os.path.isfile(path) and path.lower().endswith(".ttf"):
            return path
    return None


def pdf_safe_text(text: str, unicode_font_available: bool) -> str:
    """Remove Markdown decoration and preserve readable Roman/Latin text."""
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text)
    text = re.sub(r"^\s*[-*+]\s+", "- ", text)
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"__(.*?)__", r"\1", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"\1", text)
    text = text.replace("`", "")
    if not unicode_font_available:
        text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return text


def generate_response(user_query: str) -> str:
    response = client.chat.completions.create(
        model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a professional technology research analyst. "
                    "Provide clear, structured, and detailed comparisons using headings, "
                    "bullet points, pros/cons, and a concise final verdict. "
                    "Avoid markdown tables."
                ),
            },
            {"role": "user", "content": user_query},
        ],
        temperature=0.3,
        max_completion_tokens=1800,
    )
    return response.choices[0].message.content


def safe_pdf_write(pdf, text):
    for line in text.splitlines():
        line = line.strip()
        if not line:
            pdf.ln(4)
            continue
        pdf.multi_cell(0, 7, line)


# ---------------- RUN BUTTON ----------------
if st.button("Run Research"):
    if not query.strip():
        st.warning("Please enter a research question.")
    else:
        try:
            with st.spinner("Researching and generating your report with Groq..."):
                result = generate_response(query)
            if not result or not result.strip():
                raise RuntimeError("The model returned an empty response.")
        except Exception as exc:
            kind = exc.__class__.__name__
            if kind == "AuthenticationError":
                msg = "Groq rejected the API key. Update GROQ_API_KEY in Streamlit Cloud secrets."
            elif kind == "RateLimitError":
                # Preserve Groq's diagnostic message: it identifies whether the
                # request, token-per-minute, or daily quota was exceeded.
                details = str(exc).strip()
                response = getattr(exc, "response", None)
                headers = getattr(response, "headers", {}) or {}
                retry_after = headers.get("retry-after") or headers.get("Retry-After")
                reset_tokens = headers.get("x-ratelimit-reset-tokens")
                reset_requests = headers.get("x-ratelimit-reset-requests")
                hints = []
                if retry_after:
                    hints.append(f"Retry after: {retry_after} seconds.")
                if reset_tokens:
                    hints.append(f"Token limit reset: {reset_tokens}.")
                if reset_requests:
                    hints.append(f"Daily request quota reset: {reset_requests}.")
                msg = "Groq rejected this request with HTTP 429. "
                msg += details or "The account or model quota was exceeded."
                if hints:
                    msg += " " + " ".join(hints)
                msg += " Check your Groq Console Limits and Usage pages.";

            elif kind == "APIConnectionError":
                msg = "Could not connect to Groq. Check the network connection and retry."
            elif kind == "NotFoundError":
                msg = "Groq could not find the configured model. Set GROQ_MODEL to openai/gpt-oss-20b."
            else:
                msg = f"Research generation failed ({kind}). Retry, and check Streamlit Cloud logs if it continues."
            st.error(msg)
            st.stop()

        st.success("Research Completed!")

        # ---------------- DISPLAY ----------------
        st.subheader("📄 Generated Report")
        st.markdown(result)

        # ---------------- SAVE FILES ----------------
        os.makedirs("reports", exist_ok=True)
        with open("reports/output.md", "w", encoding="utf-8") as file:
            file.write(result)

        # ---------------- PDF GENERATION ----------------
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        unicode_font = find_unicode_font()
        if unicode_font:
            pdf.add_font("ReportFont", "", unicode_font, uni=True)
            pdf.set_font("ReportFont", size=10)
        else:
            # Core Arial is a safe fallback after unsupported glyphs are transliterated.
            pdf.set_font("Arial", size=10)

        cleaned_result = clean_text(result)
        cleaned_result = "\n".join(
            pdf_safe_text(line, bool(unicode_font)) for line in cleaned_result.splitlines()
        )
        safe_pdf_write(pdf, cleaned_result)

        pdf_bytes = pdf.output(dest="S")
        if isinstance(pdf_bytes, str):
            pdf_bytes = pdf_bytes.encode("latin-1")
        st.download_button(
            label="⬇️ Download PDF Report",
            data=bytes(pdf_bytes),
            file_name="research_report.pdf",
            mime="application/pdf"
        )
