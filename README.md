# Research Report Generator (Repository: multi-agent-research-assistant)

A Streamlit application that accepts a research or comparison question, sends it to a Groq chat-completions model, displays the returned report, and provides Markdown/PDF downloads.

> **Accurate scope:** Despite the historical repository name, the checked implementation currently makes one LLM request per research run. It does not implement multiple collaborating agents, tool orchestration, independent verification or a multi-agent workflow. This README uses the implementation's actual scope rather than the repository name.

## Current functionality

- Accepts a free-form research or comparison question.
- Calls a Groq chat-completions model using `GROQ_API_KEY`.
- Displays a structured response in Streamlit.
- Exports the generated report as Markdown and PDF.
- Handles common authentication, rate-limit and connection failures with user-facing messages.

## Stack

Python, Streamlit, Groq API and FPDF.

## Local setup

```bash
git clone https://github.com/sravan-jetangula/multi-agent-research-assistant.git
cd multi-agent-research-assistant

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements.txt
```

Set `GROQ_API_KEY` in the environment or in Streamlit secrets. Do not commit API keys.

Windows PowerShell (current terminal only):

```powershell
$env:GROQ_API_KEY = "your_groq_api_key"
streamlit run app.py
```

macOS/Linux:

```bash
export GROQ_API_KEY="your_groq_api_key"
streamlit run app.py
```

Open http://localhost:8501.

## Example prompts

- Compare two cloud platforms for a small engineering team.
- Explain the trade-offs between Python and Java for backend development.
- Compare retrieval-augmented generation with fine-tuning.

Treat generated reports as a starting point. Check important claims against primary sources before relying on them.

## Limitations

- Single LLM request; no multi-agent orchestration.
- Output quality and availability depend on the selected Groq model, API key and rate limits.
- No independent fact-checking or source-citation pipeline is implemented.
- A placeholder deployment URL was removed; no live demo is currently advertised.
- No verified UI screenshots are committed yet.

## Author

Sravan Kumar Jetangula
