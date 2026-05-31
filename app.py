"""
app.py
Streamlit UI for the BC Referral Intake Agent.
Upload a referral PDF → extract fields → validate → download Excel/JSON.
"""

import json
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from src.extract import extract_text
from src.agent import extract_fields
from src.validate import validate
from src.export import export_excel, export_json

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="BC Referral Intake Agent",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@300;400;500;600&display=swap');

    html, body, [class*="css"] {
        font-family: 'IBM Plex Sans', sans-serif;
    }

    .main { background-color: #f8f9fb; }

    .header-block {
        background: linear-gradient(135deg, #0a2342 0%, #1a3a5c 100%);
        padding: 2rem 2.5rem;
        border-radius: 12px;
        margin-bottom: 2rem;
        color: white;
    }
    .header-block h1 {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 1.6rem;
        font-weight: 600;
        margin: 0;
        letter-spacing: -0.5px;
        color: white;
    }
    .header-block p {
        font-size: 0.9rem;
        color: #a8c4e0;
        margin: 0.4rem 0 0 0;
    }

    .field-card {
        background: white;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 0.75rem 1rem;
        margin-bottom: 0.5rem;
    }
    .field-label {
        font-size: 0.7rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: #64748b;
        margin-bottom: 0.2rem;
    }
    .field-value {
        font-size: 0.95rem;
        color: #0f172a;
        font-family: 'IBM Plex Sans', sans-serif;
    }
    .field-missing {
        font-size: 0.9rem;
        color: #94a3b8;
        font-style: italic;
    }
    .field-pass { border-left: 3px solid #22c55e; }
    .field-fail { border-left: 3px solid #f59e0b; }

    .badge-pass {
        background: #dcfce7;
        color: #166534;
        padding: 0.3rem 0.8rem;
        border-radius: 99px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .badge-fail {
        background: #fef3c7;
        color: #92400e;
        padding: 0.3rem 0.8rem;
        border-radius: 99px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .badge-urgency-routine {
        background: #dbeafe; color: #1e40af;
        padding: 0.2rem 0.7rem; border-radius: 99px; font-size: 0.8rem; font-weight: 600;
    }
    .badge-urgency-urgent {
        background: #fef3c7; color: #92400e;
        padding: 0.2rem 0.7rem; border-radius: 99px; font-size: 0.8rem; font-weight: 600;
    }
    .badge-urgency-emergent {
        background: #fee2e2; color: #991b1b;
        padding: 0.2rem 0.7rem; border-radius: 99px; font-size: 0.8rem; font-weight: 600;
    }

    .raw-text-box {
        background: #1e293b;
        color: #94a3b8;
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.78rem;
        padding: 1rem;
        border-radius: 8px;
        white-space: pre-wrap;
        line-height: 1.6;
        max-height: 400px;
        overflow-y: auto;
    }

    .section-title {
        font-size: 0.75rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.1em;
        color: #64748b;
        margin: 1.2rem 0 0.6rem 0;
    }

    .stButton > button {
        background: #0a2342;
        color: white;
        border: none;
        border-radius: 8px;
        padding: 0.5rem 1.2rem;
        font-family: 'IBM Plex Sans', sans-serif;
        font-weight: 500;
        font-size: 0.9rem;
        cursor: pointer;
    }
    .stButton > button:hover { background: #1a3a5c; }

    div[data-testid="stFileUploader"] {
        border: 2px dashed #cbd5e1;
        border-radius: 10px;
        padding: 1rem;
        background: white;
    }

    .stSpinner > div { border-top-color: #0a2342 !important; }
</style>
""", unsafe_allow_html=True)

# ── Sample PDFs for demo mode ─────────────────────────────────────────────────

SAMPLE_DIR = Path("data/synthetic")
SAMPLE_FILES = {
    "Letterhead layout (referral_003.pdf)": SAMPLE_DIR / "referral_003.pdf",
    "Plain layout (referral_001.pdf)": SAMPLE_DIR / "referral_001.pdf",
    "Minimal layout (referral_002.pdf)": SAMPLE_DIR / "referral_002.pdf",
}

# ── Field display config ──────────────────────────────────────────────────────

FIELD_LABELS = {
    "patient_name": "Patient Name",
    "date_of_birth": "Date of Birth",
    "phn": "Personal Health Number",
    "urgency": "Urgency",
    "referring_physician": "Referring Physician",
    "physician_billing_number": "Billing Number",
    "clinic_name": "Clinic",
    "clinic_phone": "Clinic Phone",
    "specialist_name": "Referred To",
    "specialist_type": "Specialist Type",
    "specialty": "Specialty",
    "reason_for_referral": "Reason for Referral",
    "relevant_history": "Relevant History",
    "referral_date": "Referral Date",
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def render_field(label: str, value, passed: bool) -> None:
    border_class = "field-pass" if passed else "field-fail"
    value_html = (
        f'<div class="field-value">{value}</div>'
        if value
        else '<div class="field-missing">Not found</div>'
    )
    st.markdown(
        f'<div class="field-card {border_class}">'
        f'<div class="field-label">{label}</div>'
        f'{value_html}'
        f'</div>',
        unsafe_allow_html=True,
    )


def urgency_badge(urgency: str | None) -> str:
    if not urgency:
        return ""
    cls = f"badge-urgency-{urgency.lower()}"
    return f'<span class="{cls}">{urgency}</span>'


def process_pdf(pdf_path: Path):
    """Run full pipeline on a PDF. Returns (text, extraction, validation)."""
    text = extract_text(pdf_path)
    extraction = extract_fields(text)
    validation = validate(pdf_path.name, extraction)
    return text, extraction, validation


# ── Main app ──────────────────────────────────────────────────────────────────

def main():
    # Header
    st.markdown("""
    <div class="header-block">
        <h1>🏥 BC Referral Intake Agent</h1>
        <p>Extracts structured fields from BC medical referral PDFs · Powered by Qwen2.5:14b running locally · No data leaves your machine</p>
    </div>
    """, unsafe_allow_html=True)

    # Input section
    col_input, col_results = st.columns([1, 1.4], gap="large")

    with col_input:
        st.markdown('<div class="section-title">Upload Referral PDF</div>', unsafe_allow_html=True)
        uploaded_file = st.file_uploader(
            "Drop a referral PDF here",
            type=["pdf"],
            label_visibility="collapsed",
        )

        st.markdown('<div class="section-title">Or load a sample</div>', unsafe_allow_html=True)
        sample_choice = st.selectbox(
            "Sample referrals",
            options=["— select a sample —"] + list(SAMPLE_FILES.keys()),
            label_visibility="collapsed",
        )

        run_button = st.button("Extract Fields →", use_container_width=True)

    # Determine input source
    pdf_path = None
    source_name = None

    if run_button:
        if uploaded_file:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(uploaded_file.read())
                pdf_path = Path(tmp.name)
                source_name = uploaded_file.name
        elif sample_choice != "— select a sample —":
            pdf_path = SAMPLE_FILES[sample_choice]
            source_name = sample_choice
        else:
            st.warning("Please upload a PDF or select a sample.")

    # Process
    if pdf_path:
        with st.spinner("Extracting fields with Qwen2.5:14b..."):
            try:
                text, extraction, validation = process_pdf(pdf_path)
                st.session_state["last_result"] = (source_name, text, extraction, validation)
            except Exception as e:
                st.error(f"Extraction failed: {e}")
                st.info("Make sure Ollama is running and qwen2.5:14b is loaded.")
                return

    # Display results
    if "last_result" in st.session_state:
        source_name, text, extraction, validation = st.session_state["last_result"]
        extracted = extraction.model_dump()

        with col_input:
            st.markdown('<div class="section-title">Raw Extracted Text</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="raw-text-box">{text}</div>',
                unsafe_allow_html=True,
            )

        with col_results:
            # Validation summary
            passed_count = sum(1 for r in validation.field_results if r.passed)
            total_count = len(validation.field_results)
            badge = (
                f'<span class="badge-pass">✓ PASS {passed_count}/{total_count} fields</span>'
                if validation.passed
                else f'<span class="badge-fail">⚠ FAIL {passed_count}/{total_count} fields</span>'
            )
            st.markdown(
                f'<div style="margin-bottom:1rem">{badge} &nbsp; {urgency_badge(extracted.get("urgency"))}</div>',
                unsafe_allow_html=True,
            )

            # Build field pass/fail lookup
            field_pass = {r.field_name: r.passed for r in validation.field_results}

            # Patient section
            st.markdown('<div class="section-title">Patient</div>', unsafe_allow_html=True)
            for field in ["patient_name", "date_of_birth", "phn"]:
                render_field(FIELD_LABELS[field], extracted.get(field), field_pass.get(field, True))

            # Referral section
            st.markdown('<div class="section-title">Referral Details</div>', unsafe_allow_html=True)
            for field in ["specialist_name", "specialist_type", "specialty", "reason_for_referral", "relevant_history", "referral_date"]:
                render_field(FIELD_LABELS[field], extracted.get(field), field_pass.get(field, True))

            # Referring physician section
            st.markdown('<div class="section-title">Referring Physician</div>', unsafe_allow_html=True)
            for field in ["referring_physician", "physician_billing_number", "clinic_name", "clinic_phone"]:
                render_field(FIELD_LABELS[field], extracted.get(field), field_pass.get(field, True))

            # Export buttons
            st.markdown('<div class="section-title">Export</div>', unsafe_allow_html=True)
            dl_col1, dl_col2 = st.columns(2)

            with dl_col1:
                # Excel export
                with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
                    excel_path = Path(tmp.name)
                export_excel({source_name: extraction}, {source_name: validation}, excel_path)
                with open(excel_path, "rb") as f:
                    st.download_button(
                        "⬇ Download Excel",
                        data=f.read(),
                        file_name="referral_extraction.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                    )

            with dl_col2:
                # JSON export
                json_data = json.dumps({
                    "file": source_name,
                    "extracted_fields": extracted,
                    "validation": {
                        "passed": validation.passed,
                        "summary": validation.summary,
                    }
                }, indent=2)
                st.download_button(
                    "⬇ Download JSON",
                    data=json_data,
                    file_name="referral_extraction.json",
                    mime="application/json",
                    use_container_width=True,
                )

    else:
        with col_results:
            st.markdown("""
            <div style="background:white; border:1px solid #e2e8f0; border-radius:12px; padding:3rem; text-align:center; color:#94a3b8; margin-top:2rem;">
                <div style="font-size:2.5rem; margin-bottom:1rem">📄</div>
                <div style="font-size:0.95rem; font-weight:500; color:#64748b;">Upload a PDF or select a sample to begin</div>
                <div style="font-size:0.82rem; margin-top:0.5rem;">Extraction takes ~30 seconds with Qwen2.5:14b</div>
            </div>
            """, unsafe_allow_html=True)

    # Footer
    st.markdown("---")
    st.markdown(
        '<p style="text-align:center; color:#94a3b8; font-size:0.78rem;">'
        'Qwen2.5:14b · Ollama · pdfplumber · Streamlit · '
        'Synthetic data only — no real patient records used'
        '</p>',
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
