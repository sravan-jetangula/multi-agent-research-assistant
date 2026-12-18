# AI Research Studio

A Streamlit application that turns a research question into a detailed, multi-stage research report with downloadable PDF and PowerPoint outputs.

## What it does

- Creates a topic-specific research plan with 5–7 sections.
- Writes each section separately for more depth and coverage.
- Runs an editorial review pass to improve reasoning, coherence, and completeness.
- Displays the complete Markdown report in Streamlit.
- Exports a professionally formatted PDF with headings, readable typography, date, and page numbers.
- Builds a PowerPoint deck from the actual report sections and key analysis—not placeholder/sample slides.
- Offers the Markdown source for editing and reuse.
- Uses Groq's `openai/gpt-oss-20b` model by default, with optional `GROQ_MODEL` override.

## Important research-quality note

The current implementation performs staged LLM-based research and editorial review, but it does **not** fetch or independently verify live web sources. It does not invent citations or references. Treat generated claims as a research draft and independently verify important facts, especially current statistics, regulations, prices, and medical or financial claims.

## Tech stack

- Python and Streamlit
- Groq API
- ReportLab for PDF export
- python-pptx for PowerPoint export

## Run locally

```bash
git clone https://github.com/sravan-jetangula/multi-agent-research-assistant.git
cd multi-agent-research-assistant
python -m venv .venv
```

Windows PowerShell:
```powershell
.\.venv\Scripts\Activate.ps1
$env:GROQ_API_KEY = "your_groq_api_key"
```

macOS / Linux:
```bash
source .venv/bin/activate
export GROQ_API_KEY="your_groq_api_key"
```

Install and run:
```bash
pip install -r requirements.txt
streamlit run app.py
```

Keep API keys out of source control. On Streamlit Cloud, add `GROQ_API_KEY` under app Secrets.

## Configuration

- `GROQ_API_KEY`: required API key.
- `GROQ_MODEL`: optional model override. Defaults to `openai/gpt-oss-20b`.

## Generation workflow

1. Plan the report structure.
2. Generate each report section in a separate model call.
3. Review and revise the full report for gaps, repetition, and clarity.
4. Render the report as Markdown in the app.
5. Export the same substantive content to PDF and PowerPoint.

The PowerPoint is generated from the report's actual section content. Slide count and content therefore vary with the research question and the generated report.

## Limitations

- Quality depends on the selected model, available API quota, and topic complexity.
- More comprehensive reports require multiple model calls and may take longer or use more API quota.
- No live web retrieval or independent source verification is currently implemented.
- The project is not yet a true multi-agent system; the workflow uses staged calls to one configured LLM.

## Maintainer

**Sravan Kumar Jetangula**  
GitHub: [@sravan-jetangula](https://github.com/sravan-jetangula)
