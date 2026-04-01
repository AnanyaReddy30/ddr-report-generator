# UrbanRoof DDR Generator 🏠

An AI-powered system that reads inspection and thermal imaging PDFs and generates a professional Detailed Diagnosis Report (DDR).

---

## What It Does

1. Takes **Inspection Report PDF** + **Thermal Images PDF** as input
2. Extracts all text and images from both documents
3. Sends everything to **Claude AI** for analysis
4. Generates a structured **7-section DDR** in PDF format with images embedded

## Output Sections
1. Property Issue Summary
2. Area-wise Observations (with embedded site photos + thermal images)
3. Probable Root Cause
4. Severity Assessment
5. Recommended Actions
6. Additional Notes
7. Missing or Unclear Information

---

## Setup & Run Locally

### 1. Install Python 3.9+
Download from https://python.org

### 2. Clone / Download this project
```bash
git clone <your-repo-url>
cd ddr_project
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Run the app
```bash
streamlit run app.py
```

The app opens at **http://localhost:8501**

### 5. Use the app
1. Enter your Anthropic API key in the sidebar
2. Upload `Sample_Report.pdf` (Inspection Report)
3. Upload `Thermal_Images.pdf`
4. Click **Generate DDR Report**
5. Download the PDF

---

## Deploy on Streamlit Cloud (Free Live Link)

1. Push this project to GitHub
2. Go to **share.streamlit.io**
3. Connect your GitHub repo
4. Set main file as `app.py`
5. Add your API key as a **Secret**: `ANTHROPIC_API_KEY`
6. Deploy — you get a public URL instantly

---

## Project Structure

```
ddr_project/
├── app.py              # Main Streamlit application
├── requirements.txt    # Python dependencies
└── README.md           # This file
```

---

## Tech Stack

| Tool | Purpose |
|------|---------|
| Streamlit | Web UI & deployment |
| PyMuPDF (fitz) | Extract text & images from PDFs |
| Anthropic Claude | AI analysis & DDR generation |
| ReportLab | Generate professional PDF output |
| Pillow | Image processing |

---

## How the AI Works

The system sends Claude:
- Full text from both PDFs
- Up to 15 inspection photos
- Up to 15 thermal images

Claude analyzes all of this and returns a structured JSON with all 7 DDR sections. The app then builds a professional PDF with the right images placed under each section.

---

## Notes

- Works with **any** UrbanRoof-style inspection + thermal report, not just these sample files
- If information is missing from the documents, the report will explicitly say "Not Available"
- Conflicting data between inspection and thermal is flagged in the report
- Total generation time: ~30-60 seconds depending on file size

---

Built for UrbanRoof AI Generalist Assignment | Powered by Claude Sonnet
