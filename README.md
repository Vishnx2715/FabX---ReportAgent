# ResumeAgent — Evidence-Backed Candidate Intelligence

> **Production-grade candidate evaluation system with 100% evidence grounding, deterministic section segmentation, and zero hallucinations.**

---

## 🌟 Key Features

- **100% Grounded in Evidence:** Every extracted field and fit score claim is traceable to captured raw text spans.
- **Zero Hallucination Guarantee:** If data is missing or absent, it is explicitly marked `NOT_FOUND` with logged reasoning.
- **No-Drift Reproducibility:** Repeated runs against the same resume produce 100% identical outputs.
- **Multi-Format Ingestion:** Supports `.pdf` (text-layer), `.docx`, and `.txt` files without modifying source documents.
- **Batch Evaluation & Ranking:** Ranks multiple resumes against a target job description and generates sorted shortlists.
- **Modern Neomorphic Web Dashboard:** Clean, responsive UI with circular score meters, interactive evidence inspection modals, and 1-click CSV/JSON exports.

---

## 🚀 Quick Start

### 1. Install Dependencies
```bash
python -m venv venv
# Windows:
.\venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Run the Web Application
```bash
python web_app.py
```
Open **`http://localhost:5000`** in your browser.

### 3. Command Line Interface (CLI)

#### Single Resume Evaluation:
```bash
python agent.py --file Vishnu_Vardhan_Resume_Org.pdf --jd jd.txt
```

#### Batch Evaluation with CSV Export:
```bash
python agent.py --batch ./ --jd jd.txt --csv
```

---

## 📁 Project Structure

```
resume-agent/
├── agent.py               # Core 4-stage deterministic parsing engine
├── web_app.py             # Production Flask API & web server
├── requirements.txt       # Dependencies
├── REPORT.md              # Full 7-part engineering report
├── README.md              # Quick start guide
├── templates/
│   └── index.html         # Neomorphic web dashboard UI
├── static/
│   ├── style.css          # Neomorphic & modern soft UI stylesheet
│   └── script.js          # Interactive dashboard controller
├── profile.json           # Single resume structured output
├── shortlist.json         # Batch evaluation ranking output
└── shortlist.csv          # Recruiter spreadsheet export
```
