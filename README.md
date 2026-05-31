# Intelligent Document Extractor

Reading any BC medical referral letter with a local AI - extracting structured data from messy PDFs without sending anything to the cloud.

**100% field-level accuracy across 50 documents, 3 layout styles, 13 fields each.**

---

## Motivation

When I worked as an RPA developer at an Analytics firm in Mumbai, India, we ran feasibility studies for MNC clients. One type of task always got flagged as "not feasible yet" - anything that meant reading free-form text out of PDFs. Layouts varied too much. RPA bots needed exact field positions, and those broke the moment a document changed. So we'd scope it out and move on.

Transformer-based LLMs changed that. A model can now read a document the way a person does - by understanding it, not by scanning fixed coordinates. This project is the natural next step from those old feasibility studies: the same problem, finally solvable.

I picked BC medical referrals because the data security angle is real. Healthcare data can't go to a cloud API under PIPEDA and PHIPA. So I ran everything **locally** - the data never leaves the machine. That's exactly the concern companies raise about AI today, and a local LLM answers it directly.

---

## The problem

BC clinics still run largely on fax. A referral from Kelowna General Hospital looks nothing like one from a small clinic in Gibsons. The fields are the same - patient name, PHN, urgency, reason for referral - but they appear in different places, with different labels, in different formats.

| Old approach - Template RPA | This approach - Local LLM |
|---|---|
| Breaks when layouts change | Reads meaning, not position |
| One bot per document template | One model, any layout |
| Silent failures, hard to catch | Returns `null` instead of wrong data |
| Constant maintenance | No template maintenance |

---

## How it works

The pipeline is five straight steps: **PDF → extract text → LLM reads it → validate → export.**

1. **Generate** 50 synthetic referral PDFs across 3 layout styles, 5 specialties, 3 urgency levels. Real referrals are protected data, so synthetic approach is taken.
2. **Extract** raw text from each PDF with `pdfplumber`.
3. **Read** the text with Qwen2.5:14b running locally via Ollama - returns structured JSON (13 fields).
4. **Validate** every field (PHN must be 10 digits, dates must be valid, urgency must be one of three values).
5. **Score** against ground truth and export to Excel + JSON.

---

## Result

**100% field-level accuracy** - 50 documents, 13 fields each, 650 individual extractions, zero errors.

| Layout style | Accuracy |
|---|---|
| Letterhead (formal structured) | 100% |
| Plain (paragraph letter) | 100% |
| Minimal (messy, inconsistent labels) | 100% |

The "minimal" layout was the real test - inconsistent labels like `D.O.B:` and `Priority:` instead of the standard field names. The model handled it without a single error, because it reads meaning rather than matching templates. That's the whole point.

---

## Why local matters

One of the biggest concerns companies raise about AI automation is *"where does the data go?"* With cloud LLM APIs, the honest answer is "to someone else's server." For healthcare, that's a non-starter.

Running Qwen2.5:14b locally via Ollama means the answer is simply: **nowhere - it stays on your machine.** The model downloads once and runs entirely on local GPU. No internet during inference. No data transmitted. Full audit trail stays in-house.

The extraction layer is provider-agnostic, so the same pipeline can switch to a cloud API with a single config change if a use case allows it.

---

## Tech stack

Python 3.14 · Qwen2.5:14b · Ollama · pdfplumber · Pydantic · pandas · openpyxl · Streamlit · ReportLab · uv · pytest · ruff

Runs on a local NVIDIA RTX 4070.

---

## Running it yourself

This runs a real LLM locally, so there are two prerequisites: **Ollama** (to run the model) and **uv** (to manage Python). A GPU is strongly recommended - it works on CPU but will be much slower.

**1. Install Ollama** from [ollama.com/download](https://ollama.com/download), then pull the model:

```bash
ollama pull qwen2.5:14b   # ~9 GB download, one time
```

**2. Install uv** from [docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/).

**3. Clone and run:**

```bash
git clone https://github.com/gaurang94k/intelligent-document-extractor.git
cd intelligent-document-extractor

uv sync                                   # install Python dependencies

uv run python src/generate_pdfs.py        # generate the 50 synthetic PDFs
uv run python -m evals.eval_extraction    # run the full eval (~20 min on an RTX 4070)
uv run streamlit run app.py               # launch the demo UI
```

The 50 PDFs and ground truth are already in the repo, so you can skip step 1 of the run commands if you just want to use the app. Everything runs on your machine - no API keys, no cloud, no data leaves your computer.

---

## Project structure

```
src/
  generate_pdfs.py   synthetic referral PDF generator + ground truth
  extract.py         PDF → raw text (pdfplumber)
  agent.py           text → structured JSON (Qwen via Ollama)
  validate.py        13-field validation rules engine
  export.py          Excel + JSON export
evals/
  eval_extraction.py scores extraction against ground truth
app.py               Streamlit demo UI
data/synthetic/      50 generated PDFs + ground_truth.json
```

---

*Built by Gaurangkumar Makwana · Gibsons, BC, Canada*
*Synthetic data only. No real patient records were used.*
