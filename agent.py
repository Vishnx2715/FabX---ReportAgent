#!/usr/bin/env python3
import sys
import json
import os
import argparse
import re
import datetime
import csv
from collections import OrderedDict

# Fix Unicode output on Windows terminals (cp1252 can't encode emoji)
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# ---------- HELPER FUNCTIONS ----------
def deduplicate_list(items):
    """Remove duplicates while preserving order."""
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result

def compute_fit_score(fit_report):
    """Compute a numerical score (0-100) from fit report."""
    if not fit_report:
        return 0
    weights = {"MATCHED": 3, "PARTIAL": 1, "MISSING": 0, "NOT_FOUND": 0}
    total = sum(weights.get(item["match_status"], 0) for item in fit_report)
    max_possible = len(fit_report) * 3
    return round((total / max_possible) * 100) if max_possible > 0 else 0

# ---------- STAGE 1: EXTRACTOR ----------
def extractor(filepath):
    """Reads raw text from PDF, DOCX, or TXT files."""
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"File not found: {filepath}")
    
    ext = os.path.splitext(filepath)[1].lower()
    
    try:
        if ext == '.pdf':
            import pdfplumber
            full_text = ""
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        full_text += text + "\n"
            if not full_text.strip():
                return "UNKNOWN: No extractable text layer found (scanned image?)"
            return full_text
        
        elif ext == '.docx':
            import docx
            doc = docx.Document(filepath)
            full_text = "\n".join([para.text for para in doc.paragraphs])
            if not full_text.strip():
                return "UNKNOWN: DOCX appears empty"
            return full_text
        
        else:
            with open(filepath, 'r', encoding='utf-8') as f:
                return f.read()
    
    except Exception as e:
        return f"ERROR: Failed to extract text - {str(e)}"  # caller must check for ERROR: prefix

# ---------- STAGE 2: SEGMENTER ----------
def segmenter(raw_text):
    """Splits text into sections using header pattern matching."""
    section_patterns = {
        "Contact": [
            r'(?i)^\s*(contact|personal|profile|summary|about me)\s*$',
        ],
        "Education": [
            r'(?i)^\s*(education|academic|qualifications|university|college)\s*$',
        ],
        "Experience": [
            r'(?i)^\s*(experience|employment|work experience|work history|professional experience|career)\s*$',
        ],
        "Skills": [
            r'(?i)^\s*(skills|technical skills|core competencies|technologies|tech stack|expertise)\s*$',
        ],
        "Certifications": [
            r'(?i)^\s*(certifications|certificates|licenses|accreditations)\s*$',
        ],
        "Projects": [
            r'(?i)^\s*(projects|personal projects|portfolio|key projects)\s*$',
        ],
        "Additional": [
            r'(?i)^\s*(publications|awards|honors|achievements|languages|language|interests|references|languages known)\s*$',
        ]
    }
    
    lines = raw_text.split('\n')
    sections = {}
    current_section = "General"
    
    for sec in section_patterns.keys():
        sections[sec] = []
    sections["General"] = []
    
    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue
            
        matched = False
        for section, patterns in section_patterns.items():
            for pattern in patterns:
                if re.search(pattern, line_stripped, re.IGNORECASE):
                    if len(line_stripped) < 50:
                        current_section = section
                        matched = True
                        break
            if matched:
                break
        
        if not matched:
            sections.setdefault(current_section, []).append(line_stripped)
    
    result = {}
    for sec, lines_list in sections.items():
        if lines_list:
            result[sec] = '\n'.join(lines_list)
        else:
            result[sec] = ""
    
    return result

# ---------- STAGE 3: FIELD PARSER (STRICT + TOTAL EXPERIENCE) ----------
def field_parser(sections):
    """Extracts fields with strict validation and evidence grounding."""
    results = []
    
    contact_text = sections.get("General", "") + "\n" + sections.get("Contact", "")
    
    # ----- 1. FULL-NAME -----
    all_lines = contact_text.split('\n')
    name = ""
    for line in all_lines:
        line = line.strip()
        if line and len(line) < 60:
            if '@' in line:
                continue
            if 'http' in line.lower() or 'www' in line.lower():
                continue
            if re.search(r'\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', line):
                continue
            if re.search(r'[A-Z][a-z]+,\s*[A-Z]{2}', line):
                continue
            name = line
            break
    
    results.append({
        "field_id": "FULL-NAME",
        "category": "Contact",
        "status": "FOUND" if name else "NOT_FOUND",
        "value": name if name else None,
        "evidence": name if name else "",
        "source_section": "Contact",
        "reason": "First valid non-empty line" if name else "No valid name found"
    })
    
    # ----- 2. EMAIL -----
    email_pattern = r'[\w\.-]+@[\w\.-]+\.\w+'
    email_match = re.search(email_pattern, contact_text)
    email_value = None
    email_evidence = ""
    if email_match:
        potential_email = email_match.group(0)
        if '@' in potential_email and '.' in potential_email.split('@')[1]:
            email_value = potential_email
            email_evidence = potential_email
    
    results.append({
        "field_id": "EMAIL",
        "category": "Contact",
        "status": "FOUND" if email_value else "NOT_FOUND",
        "value": email_value if email_value else None,
        "evidence": email_evidence if email_value else "",
        "source_section": "Contact",
        "reason": "Valid email pattern found" if email_value else "No valid email found"
    })
    
    # ----- 3. PHONE -----
    phone_pattern = r'\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}'
    phone_match = re.search(phone_pattern, contact_text)
    phone_value = None
    phone_evidence = ""
    if phone_match:
        potential_phone = phone_match.group(0)
        digits_only = re.sub(r'[^0-9]', '', potential_phone)
        if len(digits_only) >= 10:
            phone_value = potential_phone
            phone_evidence = potential_phone
    
    results.append({
        "field_id": "PHONE",
        "category": "Contact",
        "status": "FOUND" if phone_value else "NOT_FOUND",
        "value": phone_value if phone_value else None,
        "evidence": phone_evidence if phone_value else "",
        "source_section": "Contact",
        "reason": "Valid 10+ digit phone pattern found" if phone_value else "No valid phone found"
    })
    
    # ----- 4. LINKEDIN -----
    linkedin_pattern = r'(?:linkedin\.com/in/|linkedin\.com/pub/)[\w/-]+'
    linkedin_match = re.search(linkedin_pattern, contact_text, re.IGNORECASE)
    linkedin_value = None
    linkedin_evidence = ""
    if linkedin_match:
        potential = linkedin_match.group(0)
        if 'linkedin.com' in potential.lower() and ('/in/' in potential.lower() or '/pub/' in potential.lower()):
            linkedin_value = potential
            linkedin_evidence = potential
    
    results.append({
        "field_id": "LINKEDIN",
        "category": "Contact",
        "status": "FOUND" if linkedin_value else "NOT_FOUND",
        "value": linkedin_value if linkedin_value else None,
        "evidence": linkedin_evidence if linkedin_value else "",
        "source_section": "Contact",
        "reason": "Valid LinkedIn URL found" if linkedin_value else "No LinkedIn URL found"
    })
    
    # ----- 5. LOCATION -----
    location_pattern = r'([A-Z][a-z]+(?:\s[A-Z][a-z]+)*),\s*([A-Z]{2})'
    location_match = re.search(location_pattern, contact_text)
    location_value = None
    location_evidence = ""
    if location_match:
        potential = location_match.group(0)
        if len(potential) < 30 and ',' in potential:
            parts = potential.split(',')
            if len(parts) == 2 and len(parts[1].strip()) == 2:
                location_value = potential
                location_evidence = potential
    
    results.append({
        "field_id": "LOCATION",
        "category": "Contact",
        "status": "FOUND" if location_value else "NOT_FOUND",
        "value": location_value if location_value else None,
        "evidence": location_evidence if location_value else "",
        "source_section": "Contact",
        "reason": "Valid City, ST pattern found" if location_value else "No valid location found"
    })
    
    # ----- 6. HIGHEST-DEGREE -----
    edu_text = sections.get("Education", "")
    degree_pattern = r'(?i)(B\.?S\.?|B\.?A\.?|M\.?S\.?|M\.?A\.?|Ph\.?D\.?|Bachelor|Master|Doctor|MBA|B\.Tech|M\.Tech|BS|BA|MS|MA|PhD)'
    degree_match = re.search(degree_pattern, edu_text)
    degree_value = None
    degree_evidence = ""
    
    if degree_match and edu_text.strip():
        degree_text = degree_match.group(0)
        lines = edu_text.split('\n')
        degree_line = ""
        for line in lines:
            if degree_text.lower() in line.lower():
                degree_line = line.strip()
                break
        
        edu_keywords = ['university', 'college', 'school', 'institute', 'bachelor', 'master', 'phd', 'mba', 'bs', 'ms']
        has_edu_context = any(kw in degree_line.lower() for kw in edu_keywords)
        
        if degree_line and has_edu_context:
            year_match = re.search(r'(19|20)\d{2}', degree_line)
            year = year_match.group(0) if year_match else ""
            degree_value = degree_line if not year else f"{degree_line} ({year})"
            degree_evidence = degree_line
        elif degree_text:
            degree_value = degree_text
            degree_evidence = degree_text
    
    results.append({
        "field_id": "HIGHEST-DEGREE",
        "category": "Education",
        "status": "FOUND" if degree_value else "NOT_FOUND",
        "value": degree_value if degree_value else None,
        "evidence": degree_evidence if degree_value else "",
        "source_section": "Education",
        "reason": "Valid degree found in Education section" if degree_value else "No valid degree found in Education section"
    })
    
    # ----- 7. LATEST-JOB-TITLE -----
    exp_text = sections.get("Experience", "")
    job_title_pattern = r'(?i)(Software|Senior|Lead|Principal|Staff|Engineer|Developer|Analyst|Manager|Director|VP|Architect|Consultant|Specialist|Associate|Intern)'
    
    latest_title = ""
    latest_evidence = ""
    
    if exp_text.strip():
        job_lines = exp_text.split('\n')
        for line in job_lines:
            line = line.strip()
            if not line:
                continue
            if re.search(job_title_pattern, line, re.IGNORECASE):
                if len(line) < 80:
                    if 'skill' not in line.lower():
                        if 'university' not in line.lower() and 'college' not in line.lower():
                            latest_title = line
                            latest_evidence = line
                            break
    
    results.append({
        "field_id": "LATEST-JOB-TITLE",
        "category": "Experience",
        "status": "FOUND" if latest_title else "NOT_FOUND",
        "value": latest_title if latest_title else None,
        "evidence": latest_evidence if latest_title else "",
        "source_section": "Experience",
        "reason": "Valid job title found in Experience section" if latest_title else "No valid job title found in Experience section"
    })
    
    # ----- 8. LATEST-COMPANY -----
    company_pattern = r'(?i)(Google|Microsoft|Amazon|Apple|Facebook|Meta|IBM|Oracle|Cisco|Salesforce|Uber|Airbnb|Netflix|Twitter|LinkedIn|PayPal|eBay|Deloitte|Accenture|Capgemini|TCS|Infosys|Wipro|HCL|Intel|Adobe|SAP|VMware|NVIDIA|AMD|Tesla|SpaceX|Stripe|Square|Shopify|Atlassian|Zoom|Slack|Pinterest|Snap|Dropbox|Box|DocuSign|Workday|ServiceNow|Splunk|Datadog|MongoDB|Elastic|Hashicorp|Palo Alto|Fortinet|CrowdStrike|Zscaler|Okta|Auth0|Twilio|SendGrid|Segment|Intercom|Notion|Figma|Canva)'
    
    company_value = None
    company_evidence = ""
    
    if exp_text.strip():
        company_match = re.search(company_pattern, exp_text, re.IGNORECASE)
        if company_match:
            company_value = company_match.group(0)
            company_evidence = company_value
    
    results.append({
        "field_id": "LATEST-COMPANY",
        "category": "Experience",
        "status": "FOUND" if company_value else "NOT_FOUND",
        "value": company_value if company_value else None,
        "evidence": company_evidence if company_value else "",
        "source_section": "Experience",
        "reason": "Known company name found in Experience section" if company_value else "No known company found in Experience section"
    })
    
    # ----- 9. SKILLS-LIST -----
    skills_text = sections.get("Skills", "")
    skills = []
    skills_evidence = ""
    
    if skills_text.strip():
        clean_text = re.sub(r'(?i)^\s*(skills|technical skills|core competencies|technologies|expertise)\s*[:;]?\s*', '', skills_text)
        parts = re.split(r'[,;|•·●\n]', clean_text)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if len(part) < 40 and len(part) > 1:
                if not re.search(r'\.\s+', part) and not re.search(r'\b(experience|education|project|role)\b', part, re.IGNORECASE):
                    skills.append(part)
        
        skills = deduplicate_list(skills)
        skills_evidence = skills_text[:200] if skills else ""
    
    results.append({
        "field_id": "SKILLS-LIST",
        "category": "Skills",
        "status": "FOUND" if skills else "NOT_FOUND",
        "value": ', '.join(skills) if skills else None,
        "evidence": skills_evidence if skills else "",
        "source_section": "Skills",
        "reason": f"{len(skills)} valid skills found" if skills else "No valid skills found in Skills section"
    })
    
    # ----- 10. CERTIFICATIONS -----
    cert_text = sections.get("Certifications", "")
    certs = []
    certs_evidence = ""
    
    if cert_text.strip():
        cert_keywords = ['certified', 'certificate', 'ccna', 'ccnp', 'aws', 'azure', 'gcp', 'pmp', 'scrum', 'agile', 
                        'itil', 'cissp', 'security+', 'network+', 'a+', 'linux+', 'rhce', 'mcp', 'mcse', 'ocp', 
                        'six sigma', 'lean', 'prince2', 'saas', 'cloud', 'kubernetes', 'docker', 'terraform']
        
        for line in cert_text.split('\n'):
            line = line.strip()
            if not line:
                continue
            if any(kw in line.lower() for kw in cert_keywords):
                if len(line) < 80:
                    if not re.search(r'\b(education|experience|skills|project)\b', line, re.IGNORECASE):
                        certs.append(line)
            else:
                if len(line) < 60 and not any(c in line for c in ['@', 'http', 'www']):
                    if 'skill' not in line.lower() and 'engineer' not in line.lower():
                        certs.append(line)
        
        certs = deduplicate_list(certs)
        certs_evidence = cert_text[:200] if certs else ""
    
    results.append({
        "field_id": "CERTIFICATIONS",
        "category": "Certifications",
        "status": "FOUND" if certs else "NOT_FOUND",
        "value": ', '.join(certs) if certs else None,
        "evidence": certs_evidence if certs else "",
        "source_section": "Certifications",
        "reason": f"{len(certs)} valid certifications found" if certs else "No valid certifications found in Certifications section"
    })
    
    # ----- 11. TOTAL-EXPERIENCE (STRETCH) -----
    exp_text = sections.get("Experience", "")
    total_years = 0
    raw_dates = []

    if exp_text.strip():
        # FIX: use non-capturing group (?:19|20) so findall returns full 4-digit year,
        # not just the captured prefix '19' or '20'
        date_pattern = r'(?:19|20)\d{2}\s*[-\u2013\u2014]\s*(?:19|20)\d{2}|(?:19|20)\d{2}\s*[-\u2013\u2014]\s*(?:Present|Current|Now)'
        matches = re.finditer(date_pattern, exp_text, re.IGNORECASE)
        for match in matches:
            span = match.group(0)
            nums = re.findall(r'(?:19|20)\d{2}', span)  # returns full years e.g. ['2021', '2024']
            if re.search(r'\b(Present|Current|Now)\b', span, re.IGNORECASE):
                if nums:
                    start = int(nums[0])
                    end = datetime.datetime.now().year
                    total_years += (end - start)
                    raw_dates.append(f"{start}-Present")
            elif len(nums) >= 2:
                start = int(nums[0])
                end = int(nums[1])
                if end >= start:  # sanity check
                    total_years += (end - start)
                    raw_dates.append(f"{start}-{end}")

    results.append({
        "field_id": "TOTAL-EXPERIENCE",
        "category": "Experience",
        "status": "FOUND" if total_years > 0 else "NOT_FOUND",
        "value": f"{total_years} years" if total_years > 0 else None,
        "evidence": f"Computed from date ranges: {', '.join(raw_dates)}" if raw_dates else "",
        "source_section": "Experience",
        "reason": f"Computed from {len(raw_dates)} date ranges: {', '.join(raw_dates)}" if raw_dates else "No date ranges found in Experience section"
    })

    # ----- 12. PROJECTS (from Projects section) -----
    proj_text = sections.get("Projects", "")
    projects = []
    proj_evidence = ""

    if proj_text.strip():
        for line in proj_text.split('\n'):
            line = line.strip()
            if not line or len(line) < 3:
                continue
            # Skip pure bullet/symbol lines
            if re.match(r'^[•\-\*\|]+$', line):
                continue
            if len(line) < 80:  # likely a project name, not a paragraph
                projects.append(re.sub(r'^[•\-\*\s]+', '', line).strip())
        projects = deduplicate_list([p for p in projects if p])
        proj_evidence = proj_text[:200] if projects else ""

    results.append({
        "field_id": "PROJECTS",
        "category": "Projects",
        "status": "FOUND" if projects else "NOT_FOUND",
        "value": '; '.join(projects[:5]) if projects else None,  # top 5 projects
        "evidence": proj_evidence if projects else "",
        "source_section": "Projects",
        "reason": f"{len(projects)} project entries found" if projects else "No Projects section found"
    })

    return results

# ---------- STAGE 4: SCORER ----------
def scorer(fields, jd_text):
    """Compares extracted fields against job description and produces fit report."""
    fit_items = []
    
    # Extract fields
    skills_field = None
    job_title_field = None
    degree_field = None
    company_field = None
    
    for field in fields:
        if field["field_id"] == "SKILLS-LIST" and field["status"] == "FOUND":
            skills_field = field
        elif field["field_id"] == "LATEST-JOB-TITLE" and field["status"] == "FOUND":
            job_title_field = field
        elif field["field_id"] == "LATEST-COMPANY" and field["status"] == "FOUND":
            company_field = field
        elif field["field_id"] == "HIGHEST-DEGREE" and field["status"] == "FOUND":
            degree_field = field
    
    jd_lower = jd_text.lower()

    def clean_skill_for_match(s):
        """Strip category prefixes like 'Programming: ' before matching."""
        s = s.strip().lower()
        if ':' in s:
            s = s.split(':', 1)[1].strip()
        return s

    # Check 1: Skills
    if skills_field and skills_field["value"]:
        skills_list = [clean_skill_for_match(s) for s in skills_field["value"].split(',')]
        matched_skills = [s for s in skills_list if s and s in jd_lower]
        
        if matched_skills:
            fit_items.append({
                "requirement": "Relevant technical skills",
                "match_status": "MATCHED",
                "explanation": f"Candidate has {len(matched_skills)} matching skills: {', '.join(matched_skills)}",
                "evidence_ref": "SKILLS-LIST",
                "confidence": "high" if len(matched_skills) >= 3 else "medium"
            })
        else:
            fit_items.append({
                "requirement": "Relevant technical skills",
                "match_status": "MISSING",
                "explanation": "No skills from resume matched the job description",
                "evidence_ref": "SKILLS-LIST",
                "confidence": "low"
            })
    
    # Check 2: Job Title
    if job_title_field:
        title_words = job_title_field["value"].lower().split()
        relevant_keywords = ['software', 'engineer', 'developer', 'analyst', 'manager', 'lead', 'senior']
        matched = any(kw in ' '.join(title_words) for kw in relevant_keywords if kw in jd_lower)
        
        fit_items.append({
            "requirement": "Relevant job title/role",
            "match_status": "MATCHED" if matched else "PARTIAL",
            "explanation": f"Current role: {job_title_field['value']}",
            "evidence_ref": "LATEST-JOB-TITLE",
            "confidence": "high" if matched else "medium"
        })
    
    # Check 3: Company
    if company_field:
        company_lower = company_field["value"].lower()
        top_tech = ['google', 'microsoft', 'amazon', 'apple', 'facebook', 'meta', 'ibm', 'oracle', 'cisco', 'salesforce']
        is_top = any(c in company_lower for c in top_tech)
        
        fit_items.append({
            "requirement": "Relevant work experience",
            "match_status": "MATCHED" if is_top else "PARTIAL",
            "explanation": f"Current employer: {company_field['value']}",
            "evidence_ref": "LATEST-COMPANY",
            "confidence": "high" if is_top else "medium"
        })
    
    # Check 4: Education
    if degree_field:
        degree_lower = degree_field["value"].lower()
        edu_keywords = ['bachelor', 'master', 'phd', 'mba', 'bs', 'ms', 'b.tech', 'm.tech']
        has_degree = any(kw in degree_lower for kw in edu_keywords)
        
        fit_items.append({
            "requirement": "Relevant education",
            "match_status": "MATCHED" if has_degree else "PARTIAL",
            "explanation": f"Candidate has: {degree_field['value']}",
            "evidence_ref": "HIGHEST-DEGREE",
            "confidence": "high" if has_degree else "medium"
        })
    
    # Check 5: Total Experience (if available)
    total_exp_field = None
    for field in fields:
        if field["field_id"] == "TOTAL-EXPERIENCE" and field["status"] == "FOUND":
            total_exp_field = field
            break
    
    if total_exp_field:
        fit_items.append({
            "requirement": "Relevant work experience (years)",
            "match_status": "MATCHED",
            "explanation": f"Candidate has {total_exp_field['value']} of experience",
            "evidence_ref": "TOTAL-EXPERIENCE",
            "confidence": "high" if float(total_exp_field['value'].split()[0]) >= 3 else "medium"
        })
    
    # Emit explicit MISSING items for required checks where field was absent
    present_reqs = {item["requirement"] for item in fit_items}
    if "Relevant technical skills" not in present_reqs:
        fit_items.append({
            "requirement": "Relevant technical skills",
            "match_status": "NOT_FOUND",
            "explanation": "Skills section not found or empty in resume",
            "evidence_ref": "SKILLS-LIST",
            "confidence": "high"
        })
    if "Relevant education" not in present_reqs:
        fit_items.append({
            "requirement": "Relevant education",
            "match_status": "NOT_FOUND",
            "explanation": "Education section not found or no degree detected",
            "evidence_ref": "HIGHEST-DEGREE",
            "confidence": "high"
        })

    # No-drift sorting: MATCHED → PARTIAL → MISSING → NOT_FOUND, then alphabetical by requirement
    status_order = {"MATCHED": 0, "PARTIAL": 1, "MISSING": 2, "NOT_FOUND": 3}
    fit_items.sort(key=lambda x: (status_order.get(x["match_status"], 99), x["requirement"]))

    return fit_items

# ---------- PROCESS SINGLE RESUME ----------
def process_single_resume(resume_path, jd_input):
    """Process one resume and return profile dict. jd_input can be a file path or raw JD text."""
    raw_text = extractor(resume_path)

    # Requirement 9: fail loudly if file could not be read at all
    if raw_text.startswith("ERROR:") or raw_text.startswith("UNKNOWN:"):
        raise RuntimeError(raw_text)

    sections = segmenter(raw_text)
    fields = field_parser(sections)
    
    if os.path.exists(jd_input):
        with open(jd_input, 'r', encoding='utf-8') as f:
            jd_text = f.read()
    else:
        jd_text = jd_input

    fit_report = scorer(fields, jd_text)
    score = compute_fit_score(fit_report)
    return {
        "fields": fields,
        "fit_report": fit_report,
        "overall_score": score
    }

def process_raw_text(resume_text, jd_text):
    """Process resume raw text directly without file reading."""
    if not resume_text or not resume_text.strip():
        raise ValueError("Resume text is empty")
    sections = segmenter(resume_text)
    fields = field_parser(sections)
    fit_report = scorer(fields, jd_text)
    score = compute_fit_score(fit_report)
    return {
        "fields": fields,
        "fit_report": fit_report,
        "overall_score": score
    }

# ---------- BATCH MODE ----------
def batch_mode(batch_folder, jd_path, export_csv_flag=False):
    """Process multiple resumes and output ranked shortlist."""
    if not os.path.isdir(batch_folder):
        print(f"❌ Error: '{batch_folder}' is not a directory.")
        sys.exit(1)
    
    results = []
    for filename in os.listdir(batch_folder):
        if filename.lower().endswith(('.pdf', '.docx', '.txt')):
            filepath = os.path.join(batch_folder, filename)
            print(f"▶ Processing: {filename}")
            try:
                profile = process_single_resume(filepath, jd_path)
                results.append({
                    "filename": filename,
                    "score": profile["overall_score"],
                    "profile": profile
                })
            except Exception as e:
                print(f"   ⚠️ Error: {e}")
    
    # Sort by score descending
    results.sort(key=lambda x: x["score"], reverse=True)
    
    # Write shortlist.json
    with open("shortlist.json", "w", encoding='utf-8') as f:
        json.dump(results, f, indent=2)
    
    # Print shortlist
    print("\n📊 SHORTLIST (sorted by fit score):")
    for i, r in enumerate(results, 1):
        print(f"   {i}. {r['filename']} — Score: {r['score']}%")
    
    # Export CSV if requested
    if export_csv_flag and results:
        export_shortlist_csv(results)
    
    print("\n✅ Shortlist saved to shortlist.json")
    return results

# ---------- CSV EXPORT ----------
def export_shortlist_csv(shortlist, filename="shortlist.csv"):
    """Export shortlist to CSV file."""
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["Rank", "Filename", "Score (%)", "Matched", "Partial", "Missing"])
        for i, item in enumerate(shortlist, 1):
            fit_report = item["profile"]["fit_report"]
            matched = sum(1 for r in fit_report if r["match_status"] == "MATCHED")
            partial = sum(1 for r in fit_report if r["match_status"] == "PARTIAL")
            missing = sum(1 for r in fit_report if r["match_status"] in ("MISSING", "NOT_FOUND"))
            writer.writerow([i, item["filename"], item["score"], matched, partial, missing])
    print(f"✅ CSV exported to {filename}")

# ---------- MAIN PIPELINE ----------
def main():
    parser = argparse.ArgumentParser(description="Resume Parser Agent")
    parser.add_argument("--file", help="Path to resume file (PDF, DOCX, or TXT)")
    parser.add_argument("--batch", help="Path to folder with multiple resumes")
    parser.add_argument("--jd", required=True, help="Path to job description text file")
    parser.add_argument("--csv", action="store_true", help="Export CSV in batch mode")
    args = parser.parse_args()
    
    # Validate JD exists
    if not os.path.exists(args.jd):
        print(f"❌ Error: JD file '{args.jd}' not found.")
        sys.exit(1)
    
    # Batch mode
    if args.batch:
        batch_mode(args.batch, args.jd, args.csv)
        sys.exit(0)
    
    # Single mode
    if not args.file:
        print("❌ Error: Either --file or --batch is required.")
        parser.print_help()
        sys.exit(1)
    
    if not os.path.exists(args.file):
        print(f"❌ Error: Resume file '{args.file}' not found.")
        sys.exit(1)
    
    print(f"▶ Processing: {args.file} against {args.jd}")
    
    try:
        profile = process_single_resume(args.file, args.jd)
        
        # Write profile.json
        with open("profile.json", "w", encoding='utf-8') as f:
            json.dump(profile, f, indent=2)
        
        print(f"\n📈 Overall Fit Score: {profile['overall_score']}%")
        print("\n✅ SUCCESS! profile.json generated.")
        print(json.dumps(profile, indent=2))
        
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
    
    sys.exit(0)

if __name__ == "__main__":
    main()