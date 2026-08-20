#!/usr/bin/env python3
"""
Resume Parser Agent — Production Web Application & Gmail Ingestion Gateway
Flask Backend providing real-time resume parsing, JD matching, batch ranking, and live Gmail sync.
"""

import os
import sys
import json
import csv
import io
import tempfile
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file, Response, session, redirect, url_for
from flask_cors import CORS
from werkzeug.utils import secure_filename

# Ensure current directory is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent import (
    process_single_resume,
    process_raw_text,
    export_shortlist_csv,
    compute_fit_score
)
from gmail_engine import (
    test_gmail_connection,
    fetch_resumes_from_gmail,
    generate_mock_gmail_inbox
)

app = Flask(__name__, static_folder='static', template_folder='templates')
app.secret_key = 'resumeagent-secure-admin-secret-key-2026'
CORS(app)

# INTERNAL ADMIN CREDENTIALS
ADMIN_CREDENTIALS = {
    "admin123@gmail.com": "fabx"
}

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
GMAIL_ATTACHMENTS_FOLDER = os.path.join(UPLOAD_FOLDER, 'gmail_resumes')
os.makedirs(GMAIL_ATTACHMENTS_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024 * 1024  # 64 MB max

ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt'}

# In-memory storage for latest session outputs
SESSION_STORE = {
    "latest_profile": None,
    "latest_shortlist": [],
    "gmail_applicants": [],
    "last_updated": None
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        if session.get('user'):
            return redirect(url_for('index'))
        return render_template('login.html')

    data = request.get_json() or {}
    email = data.get('email', '').strip().lower()
    password = data.get('password', '').strip()

    if email in ADMIN_CREDENTIALS and ADMIN_CREDENTIALS[email] == password:
        session['user'] = email
        return jsonify({"success": True, "redirect": "/"})
    
    return jsonify({"success": False, "error": "Invalid recruiter email or security password."}), 401

@app.route('/logout', methods=['GET'])
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
def index():
    if not session.get('user'):
        return redirect(url_for('login'))
    return render_template('index.html', user_email=session.get('user'))

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "ok",
        "service": "Resume Parser Agent Web Application & Gmail Ingestion Gateway",
        "grounding_engine": "Deterministic Allowlist & Evidence-Anchored Extractor v2.0",
        "gmail_sync_status": "ready",
        "timestamp": datetime.utcnow().isoformat()
    })

@app.route('/sample-data', methods=['GET'])
def sample_data():
    sample_jd = (
        "Senior Software Engineer\n"
        "Requirements:\n"
        "- 3+ years of experience in Software Engineering / Full-Stack Development\n"
        "- Strong proficiency in Python, SQL, PostgreSQL, Docker, and REST APIs\n"
        "- Experience with Cloud platforms (AWS, GCP, or Azure)\n"
        "- Bachelor's or Master's degree in Computer Science, Engineering or related field\n"
        "- Solid understanding of database architecture and modern web technologies"
    )
    
    sample_resumes = [
        {
            "name": "Vishnu_Vardhan (Clean PDF)",
            "filename": "Vishnu_Vardhan_Resume_Org.pdf"
        },
        {
            "name": "Saranya_A (Multi-section PDF)",
            "filename": "saranya_resume.pdf"
        },
        {
            "name": "John_Doe (Standard TXT)",
            "filename": "resume.txt"
        }
    ]
    
    return jsonify({
        "sample_jd": sample_jd,
        "sample_resumes": sample_resumes
    })

# ----------------- GMAIL INTEGRATION ENDPOINTS -----------------

@app.route('/gmail/test-connection', methods=['POST'])
def test_gmail():
    """Test Gmail IMAP login credentials."""
    data = request.get_json() or {}
    email_user = data.get('email', '').strip()
    app_password = data.get('app_password', '').strip()

    if not email_user or not app_password:
        return jsonify({"success": False, "error": "Email address and 16-character App Password are required."}), 400

    success, message = test_gmail_connection(email_user, app_password)
    if success:
        return jsonify({"success": True, "message": "Successfully connected to Gmail IMAP!"})
    else:
        return jsonify({"success": False, "error": message}), 401

@app.route('/gmail/sync-and-evaluate', methods=['POST'])
def gmail_sync():
    """
    Connects to Gmail, fetches unread candidate emails with resume attachments,
    evaluates each against the provided Job Description, and generates an automated shortlist.
    """
    data = request.get_json() or {}
    email_user = data.get('email', '').strip()
    app_password = data.get('app_password', '').strip()
    jd_text = data.get('jd_text', '').strip()
    search_query = data.get('search_query', 'ALL').strip()
    max_emails = int(data.get('max_emails', 10))

    if not jd_text:
        return jsonify({"error": "Job Description text is required for candidate evaluation."}), 400

    if not email_user or not app_password:
        return jsonify({"error": "Gmail address and App Password are required."}), 400

    try:
        # Fetch email attachments
        email_items = fetch_resumes_from_gmail(
            email_user=email_user,
            app_password=app_password,
            search_criterion=search_query,
            max_emails=max_emails,
            output_dir=GMAIL_ATTACHMENTS_FOLDER
        )

        if not email_items:
            return jsonify({
                "count": 0,
                "message": "No matching emails with PDF/DOCX resume attachments found in inbox.",
                "applicants": []
            })

        # Process each attachment with agent.py
        applicants = []
        for item in email_items:
            file_path = item["file_path"]
            try:
                profile = process_single_resume(file_path, jd_text)
                name_field = next((f["value"] for f in profile.get("fields", []) if f["field_id"] == "FULL-NAME" and f["status"] == "FOUND"), item["sender"])
                
                applicants.append({
                    "email_id": item["email_id"],
                    "sender_name": name_field or item["sender"],
                    "sender_email": item["sender_email"],
                    "subject": item["subject"],
                    "date": item["date"],
                    "attachment_name": item["attachment_name"],
                    "score": profile["overall_score"],
                    "profile": profile
                })
            except Exception as e:
                applicants.append({
                    "email_id": item["email_id"],
                    "sender_name": item["sender"],
                    "sender_email": item["sender_email"],
                    "subject": item["subject"],
                    "date": item["date"],
                    "attachment_name": item["attachment_name"],
                    "score": 0,
                    "error": str(e),
                    "profile": {
                        "fields": [],
                        "fit_report": [{
                            "requirement": "Attachment Parsing",
                            "match_status": "NOT_FOUND",
                            "explanation": f"Failed: {str(e)}",
                            "evidence_ref": "NONE",
                            "confidence": "high"
                        }],
                        "overall_score": 0
                    }
                })

        # Sort applicants by score descending
        applicants.sort(key=lambda x: x["score"], reverse=True)

        SESSION_STORE["gmail_applicants"] = applicants
        SESSION_STORE["latest_shortlist"] = [
            {"filename": a["attachment_name"], "score": a["score"], "profile": a["profile"]}
            for a in applicants
        ]
        SESSION_STORE["last_updated"] = datetime.now().isoformat()

        # Save to shortlist.json and csv
        with open("shortlist.json", "w", encoding="utf-8") as sf:
            json.dump(SESSION_STORE["latest_shortlist"], sf, indent=2)

        export_shortlist_csv(SESSION_STORE["latest_shortlist"], "shortlist.csv")

        return jsonify({
            "count": len(applicants),
            "source": "live_gmail",
            "applicants": applicants
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/gmail/mock-sync', methods=['POST'])
def mock_gmail_sync():
    """
    Simulates incoming Gmail emails with resume attachments for seamless live demonstrations.
    """
    data = request.get_json() or {}
    jd_text = data.get('jd_text', '').strip()
    if not jd_text:
        jd_text = "Software Engineer with Python, SQL, Cloud experience, B.Tech/BS degree"

    mock_emails = generate_mock_gmail_inbox(GMAIL_ATTACHMENTS_FOLDER)
    applicants = []

    for item in mock_emails:
        file_path = item["file_path"]
        if file_path and os.path.exists(file_path):
            try:
                profile = process_single_resume(file_path, jd_text)
                name_field = next((f["value"] for f in profile.get("fields", []) if f["field_id"] == "FULL-NAME" and f["status"] == "FOUND"), item["sender"])
                applicants.append({
                    "email_id": item["email_id"],
                    "sender_name": name_field,
                    "sender_email": item["sender_email"],
                    "subject": item["subject"],
                    "date": item["date"],
                    "attachment_name": item["attachment_name"],
                    "score": profile["overall_score"],
                    "profile": profile
                })
            except Exception as e:
                pass

    applicants.sort(key=lambda x: x["score"], reverse=True)

    SESSION_STORE["gmail_applicants"] = applicants
    SESSION_STORE["latest_shortlist"] = [
        {"filename": a["attachment_name"], "score": a["score"], "profile": a["profile"]}
        for a in applicants
    ]
    SESSION_STORE["last_updated"] = datetime.now().isoformat()

    # Save to shortlist.json and csv
    with open("shortlist.json", "w", encoding="utf-8") as sf:
        json.dump(SESSION_STORE["latest_shortlist"], sf, indent=2)

    export_shortlist_csv(SESSION_STORE["latest_shortlist"], "shortlist.csv")

    return jsonify({
        "count": len(applicants),
        "source": "simulated_inbox",
        "applicants": applicants
    })

# ----------------- STANDARD PARSER ENDPOINTS -----------------

@app.route('/parse', methods=['POST'])
def parse():
    """
    Handles single resume or batch multi-file resume parsing against a Job Description.
    """
    try:
        jd_text = request.form.get('jd_text', '').strip()
        
        # Check if JD file was provided
        if not jd_text and 'jd_file' in request.files:
            jd_file = request.files['jd_file']
            if jd_file and allowed_file(jd_file.filename):
                jd_text = jd_file.read().decode('utf-8', errors='ignore').strip()
        
        if not jd_text:
            return jsonify({"error": "Job description text or file is required."}), 400

        files = request.files.getlist('resumes') or request.files.getlist('resume')
        
        if not files or (len(files) == 1 and files[0].filename == ''):
            if 'file' in request.files:
                files = [request.files['file']]

        valid_files = [f for f in files if f and f.filename and allowed_file(f.filename)]
        
        if not valid_files:
            raw_resume_text = request.form.get('resume_text', '').strip()
            if raw_resume_text:
                profile = process_raw_text(raw_resume_text, jd_text)
                SESSION_STORE["latest_profile"] = profile
                SESSION_STORE["last_updated"] = datetime.now().isoformat()
                
                with open("profile.json", "w", encoding="utf-8") as pf:
                    json.dump(profile, pf, indent=2)
                    
                return jsonify({
                    "mode": "single",
                    "filename": "pasted_resume.txt",
                    "profile": profile,
                    "overall_score": profile["overall_score"]
                })
            return jsonify({"error": "No valid resume files (.pdf, .docx, .txt) were uploaded."}), 400

        # SINGLE FILE MODE
        if len(valid_files) == 1:
            uploaded_file = valid_files[0]
            filename = secure_filename(uploaded_file.filename) or "resume_upload"
            temp_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{datetime.now().timestamp()}_{filename}")
            uploaded_file.save(temp_path)

            try:
                profile = process_single_resume(temp_path, jd_text)
                profile["filename"] = filename
                SESSION_STORE["latest_profile"] = profile
                SESSION_STORE["last_updated"] = datetime.now().isoformat()

                with open("profile.json", "w", encoding="utf-8") as pf:
                    json.dump(profile, pf, indent=2)

                return jsonify({
                    "mode": "single",
                    "filename": filename,
                    "profile": profile,
                    "overall_score": profile["overall_score"]
                })
            finally:
                if os.path.exists(temp_path):
                    try:
                        os.remove(temp_path)
                    except Exception:
                        pass

        # BATCH MODE (Multiple resumes)
        batch_results = []
        for uploaded_file in valid_files:
            filename = secure_filename(uploaded_file.filename) or "resume_upload"
            temp_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{datetime.now().timestamp()}_{filename}")
            uploaded_file.save(temp_path)

            try:
                profile = process_single_resume(temp_path, jd_text)
                batch_results.append({
                    "filename": filename,
                    "score": profile["overall_score"],
                    "profile": profile
                })
            except Exception as e:
                batch_results.append({
                    "filename": filename,
                    "score": 0,
                    "error": str(e),
                    "profile": {
                        "fields": [],
                        "fit_report": [{
                            "requirement": "File Extraction",
                            "match_status": "NOT_FOUND",
                            "explanation": f"Failed to extract text: {str(e)}",
                            "evidence_ref": "NONE",
                            "confidence": "high"
                        }],
                        "overall_score": 0
                    }
                })
            finally:
                if os.path.exists(temp_path):
                    try:
                        os.remove(temp_path)
                    except Exception:
                        pass

        batch_results.sort(key=lambda x: (x["score"], x["filename"]), reverse=True)
        
        SESSION_STORE["latest_shortlist"] = batch_results
        SESSION_STORE["last_updated"] = datetime.now().isoformat()

        with open("shortlist.json", "w", encoding="utf-8") as sf:
            json.dump(batch_results, sf, indent=2)
        
        export_shortlist_csv(batch_results, "shortlist.csv")

        return jsonify({
            "mode": "batch",
            "count": len(batch_results),
            "shortlist": batch_results
        })

    except Exception as e:
        return jsonify({"error": f"Server processing error: {str(e)}"}), 500

@app.route('/download/csv', methods=['GET'])
def download_csv():
    """Export the latest batch shortlist or single profile as a CSV spreadsheet."""
    shortlist = SESSION_STORE.get("latest_shortlist")
    gmail_applicants = SESSION_STORE.get("gmail_applicants")
    single_profile = SESSION_STORE.get("latest_profile")
    
    output = io.StringIO()
    writer = csv.writer(output)

    if gmail_applicants:
        writer.writerow(["Rank", "Candidate Name", "Email Address", "Email Subject", "Attachment", "Score (%)", "Matched Reqs", "Partial", "Missing"])
        for i, a in enumerate(gmail_applicants, 1):
            fit_report = a.get("profile", {}).get("fit_report", [])
            matched = sum(1 for r in fit_report if r.get("match_status") == "MATCHED")
            partial = sum(1 for r in fit_report if r.get("match_status") == "PARTIAL")
            missing = sum(1 for r in fit_report if r.get("match_status") in ("MISSING", "NOT_FOUND"))
            writer.writerow([i, a.get("sender_name", ""), a.get("sender_email", ""), a.get("subject", ""), a.get("attachment_name", ""), a.get("score", 0), matched, partial, missing])
        filename = f"gmail_applicants_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    elif shortlist:
        writer.writerow(["Rank", "Candidate/Filename", "Score (%)", "Matched Requirements", "Partial", "Missing / Not Found"])
        for i, item in enumerate(shortlist, 1):
            fit_report = item.get("profile", {}).get("fit_report", [])
            matched = sum(1 for r in fit_report if r.get("match_status") == "MATCHED")
            partial = sum(1 for r in fit_report if r.get("match_status") == "PARTIAL")
            missing = sum(1 for r in fit_report if r.get("match_status") in ("MISSING", "NOT_FOUND"))
            writer.writerow([i, item.get("filename", "Unknown"), item.get("score", 0), matched, partial, missing])
        filename = f"shortlist_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    elif single_profile:
        writer.writerow(["Field ID", "Category", "Status", "Value", "Evidence Captured", "Source Section", "Extraction Reason"])
        for field in single_profile.get("fields", []):
            writer.writerow([
                field.get("field_id", ""),
                field.get("category", ""),
                field.get("status", ""),
                field.get("value", "") or "N/A",
                field.get("evidence", ""),
                field.get("source_section", ""),
                field.get("reason", "")
            ])
        writer.writerow([])
        writer.writerow(["Requirement", "Match Status", "Confidence", "Explanation", "Evidence Reference"])
        for fit in single_profile.get("fit_report", []):
            writer.writerow([
                fit.get("requirement", ""),
                fit.get("match_status", ""),
                fit.get("confidence", ""),
                fit.get("explanation", ""),
                fit.get("evidence_ref", "")
            ])
        filename = f"profile_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    else:
        if os.path.exists("shortlist.csv"):
            return send_file("shortlist.csv", as_attachment=True, download_name="shortlist.csv")
        return jsonify({"error": "No processed data available to export."}), 404

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename={filename}"}
    )

@app.route('/download/json', methods=['GET'])
def download_json():
    """Export current profile.json or shortlist.json."""
    if SESSION_STORE.get("gmail_applicants"):
        return Response(
            json.dumps(SESSION_STORE["gmail_applicants"], indent=2),
            mimetype="application/json",
            headers={"Content-Disposition": f"attachment;filename=gmail_applicants_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"}
        )
    elif SESSION_STORE.get("latest_shortlist"):
        return Response(
            json.dumps(SESSION_STORE["latest_shortlist"], indent=2),
            mimetype="application/json",
            headers={"Content-Disposition": f"attachment;filename=shortlist_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"}
        )
    elif SESSION_STORE.get("latest_profile"):
        return Response(
            json.dumps(SESSION_STORE["latest_profile"], indent=2),
            mimetype="application/json",
            headers={"Content-Disposition": f"attachment;filename=profile_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"}
        )
    elif os.path.exists("profile.json"):
        return send_file("profile.json", as_attachment=True, download_name="profile.json")
    return jsonify({"error": "No profile JSON generated yet."}), 404

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"🚀 Resume Parser Agent Web Server starting on http://localhost:{port}")
    app.run(host='0.0.0.0', port=port, debug=True)
