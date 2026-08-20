#!/usr/bin/env python3
"""
Gmail Ingestion Engine for ResumeParserAgent
Connects via IMAP to Gmail, retrieves incoming job application emails,
extracts PDF/DOCX resume attachments, and prepares them for agent evaluation.
"""

import os
import sys
import email
import imaplib
import re
from datetime import datetime
from email.header import decode_header

# Supported resume extensions
ALLOWED_EXTS = {'.pdf', '.docx', '.txt'}

def decode_mime_words(s):
    """Safely decode MIME encoded email subject/sender headers."""
    if not s:
        return ""
    decoded_fragments = decode_header(s)
    result = []
    for fragment, encoding in decoded_fragments:
        if isinstance(fragment, bytes):
            if encoding:
                try:
                    result.append(fragment.decode(encoding, errors='ignore'))
                except Exception:
                    result.append(fragment.decode('utf-8', errors='ignore'))
            else:
                result.append(fragment.decode('utf-8', errors='ignore'))
        else:
            result.append(str(fragment))
    return "".join(result)

def test_gmail_connection(email_user, app_password):
    """Validates Gmail IMAP connection with provided credentials."""
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        mail.login(email_user, app_password.replace(" ", ""))
        mail.logout()
        return True, "Connection successful"
    except Exception as e:
        return False, str(e)

def fetch_resumes_from_gmail(email_user, app_password, search_criterion='ALL', max_emails=15, output_dir='uploads/gmail_resumes', mark_as_read=False):
    """
    Connects to Gmail inbox, finds emails with resume attachments (PDF/DOCX/TXT),
    saves them to output_dir, and returns a list of candidate email metadata.
    Uses Gmail-native X-GM-RAW search to pinpoint attachment emails directly.
    """
    os.makedirs(output_dir, exist_ok=True)
    results = []

    clean_password = app_password.replace(" ", "").strip()
    clean_user = email_user.strip()
    
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        mail.login(clean_user, clean_password)

        # Select INBOX first, fallback to '[Gmail]/All Mail' if needed
        select_status, _ = mail.select("INBOX")
        if select_status != "OK":
            mail.select('"[Gmail]/All Mail"')

        # Build optimized search queries
        mail_ids = []
        
        # 1. Try Gmail-native X-GM-RAW search (super fast & accurate for attachments)
        try:
            raw_query = 'has:attachment (filename:pdf OR filename:docx OR filename:txt)'
            if search_criterion == 'UNSEEN':
                raw_query = 'is:unread ' + raw_query
            
            status, messages = mail.search(None, f'X-GM-RAW "{raw_query}"')
            if status == "OK" and messages[0]:
                mail_ids = messages[0].split()
        except Exception:
            mail_ids = []

        # 2. Fallback to standard IMAP search if X-GM-RAW isn't supported or returned 0
        if not mail_ids:
            crit = search_criterion if search_criterion in ['ALL', 'UNSEEN'] else 'ALL'
            status, messages = mail.search(None, crit)
            if status == "OK" and messages[0]:
                mail_ids = messages[0].split()

        # 3. If still nothing in INBOX and user asked for ALL, try [Gmail]/All Mail
        if not mail_ids:
            try:
                mail.select('"[Gmail]/All Mail"')
                status, messages = mail.search(None, 'ALL')
                if status == "OK" and messages[0]:
                    mail_ids = messages[0].split()
            except Exception:
                pass

        if not mail_ids:
            mail.logout()
            return []

        # Scan recent emails (up to 50) until we collect up to max_emails with valid attachments
        mail_ids.reverse()
        scan_pool = mail_ids[:50]

        for mid in scan_pool:
            if len(results) >= max_emails:
                break

            status, data = mail.fetch(mid, '(RFC822)')
            if status != 'OK' or not data or not data[0] or not isinstance(data[0], tuple):
                continue

            raw_email = data[0][1]
            msg = email.message_from_bytes(raw_email)

            subject = decode_mime_words(msg.get("Subject", "Job Application"))
            sender = decode_mime_words(msg.get("From", "Candidate"))
            date_str = msg.get("Date", "")

            # Extract clean sender email and name
            email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', sender)
            sender_email = email_match.group(0) if email_match else sender
            sender_name = re.sub(r'<.*?>', '', sender).strip(' "\'')
            if not sender_name:
                sender_name = sender_email.split('@')[0].replace('.', ' ').title()

            # Walk through email parts to find PDF/DOCX attachments
            found_attachment_in_email = False
            for part in msg.walk():
                if part.is_multipart():
                    continue

                content_disposition = str(part.get("Content-Disposition", ""))
                content_type = str(part.get_content_type() or "")
                filename = part.get_filename()

                if filename:
                    filename = decode_mime_words(filename)
                
                # Check extension
                ext = os.path.splitext(filename or "")[1].lower() if filename else ""
                
                # Also detect PDF / DOCX by content-type if filename is missing
                if not ext:
                    if 'pdf' in content_type:
                        ext = '.pdf'
                        filename = f"resume_{mid.decode('utf-8', errors='ignore')}.pdf"
                    elif 'word' in content_type or 'officedocument' in content_type:
                        ext = '.docx'
                        filename = f"resume_{mid.decode('utf-8', errors='ignore')}.docx"

                if ext in ALLOWED_EXTS:
                    payload = part.get_payload(decode=True)
                    if payload and len(payload) > 100:  # Valid non-empty file
                        timestamp_prefix = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
                        clean_filename = re.sub(r'[^\w\.-]', '_', filename or "attachment.pdf")
                        saved_path = os.path.join(output_dir, f"{timestamp_prefix}_{clean_filename}")

                        with open(saved_path, "wb") as f:
                            f.write(payload)

                        results.append({
                            "email_id": mid.decode('utf-8', errors='ignore'),
                            "sender": sender,
                            "sender_name": sender_name,
                            "sender_email": sender_email,
                            "subject": subject,
                            "date": date_str,
                            "attachment_name": filename or clean_filename,
                            "file_path": saved_path,
                            "file_size": len(payload)
                        })
                        found_attachment_in_email = True

        mail.logout()
        return results

    except Exception as e:
        error_msg = str(e)
        if "AUTHENTICATIONFAILED" in error_msg or "Invalid credentials" in error_msg:
            raise RuntimeError("Gmail Authentication Failed: Please verify your Gmail address and 16-character Google App Password (not your regular account password).")
        raise RuntimeError(f"Gmail Sync Error: {error_msg}")

def generate_mock_gmail_inbox(output_dir='uploads/gmail_resumes'):
    """
    Generates realistic simulated candidate application emails for live demos
    when live Gmail credentials are not being used.
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # We will reference our available sample resumes
    base_dir = os.path.dirname(os.path.abspath(__file__))
    vishnu_src = os.path.join(base_dir, "Vishnu_Vardhan_Resume_Org.pdf")
    saranya_src = os.path.join(base_dir, "saranya_resume.pdf")
    john_src = os.path.join(base_dir, "resume.txt")

    mock_emails = [
        {
            "email_id": "MOCK-101",
            "sender": "Vishnu Vardhan <vishnuvardhanvn27@gmail.com>",
            "sender_email": "vishnuvardhanvn27@gmail.com",
            "subject": "Application for Software Engineer Role - Vishnu Vardhan",
            "date": datetime.now().strftime("%a, %d %b %Y %H:%M:%S"),
            "attachment_name": "Vishnu_Vardhan_Resume.pdf",
            "file_path": vishnu_src if os.path.exists(vishnu_src) else None,
            "file_size": 368859
        },
        {
            "email_id": "MOCK-102",
            "sender": "Saranya Arumugam <asaranya8970@gmail.com>",
            "sender_email": "asaranya8970@gmail.com",
            "subject": "Job Application: Full Stack Developer / Software Engineer",
            "date": datetime.now().strftime("%a, %d %b %Y %H:%M:%S"),
            "attachment_name": "Saranya_A_Resume.pdf",
            "file_path": saranya_src if os.path.exists(saranya_src) else None,
            "file_size": 4135770
        },
        {
            "email_id": "MOCK-103",
            "sender": "John Doe <john.doe@email.com>",
            "sender_email": "john.doe@email.com",
            "subject": "Resume Submission: Senior Backend Engineer - Python/SQL",
            "date": datetime.now().strftime("%a, %d %b %Y %H:%M:%S"),
            "attachment_name": "John_Doe_CV.txt",
            "file_path": john_src if os.path.exists(john_src) else None,
            "file_size": 189
        }
    ]

    return mock_emails
