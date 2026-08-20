/**
 * ResumeAgent — Production Interactive Controller & Rankings Engine
 * Supports Top 5 / Top 10 / Top 20 / All filtering, Min-score thresholding,
 * Grounded Evidence Modal, Batch Leaderboards, and Gmail Auto-Sync.
 */

document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements - Studio Form & Dropzone
    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('file-input');
    const fileListContainer = document.getElementById('file-list-container');
    const fileItemsList = document.getElementById('file-items-list');
    const fileCountLabel = document.getElementById('file-count-label');
    const btnClearFiles = document.getElementById('btn-clear-files');
    const jdInput = document.getElementById('jd-input');
    const btnRunParse = document.getElementById('btn-run-parse');

    // Mode Switcher Elements
    const btnModeFile = document.getElementById('btn-mode-file');
    const btnModeGmail = document.getElementById('btn-mode-gmail');
    const panelFileUpload = document.getElementById('panel-file-upload');
    const panelGmailSync = document.getElementById('panel-gmail-sync');
    const navGmailTrigger = document.getElementById('nav-gmail-trigger');

    // Gmail Ingestion Elements
    const gmailEmailInput = document.getElementById('gmail-email');
    const gmailPasswordInput = document.getElementById('gmail-password');
    const gmailFilterSelect = document.getElementById('gmail-filter');
    const gmailMaxEmailsInput = document.getElementById('gmail-max-emails');
    const btnHelpAppPwd = document.getElementById('btn-help-app-pwd');
    const gmailHelpAccordion = document.getElementById('gmail-help-accordion');
    const btnSyncLiveGmail = document.getElementById('btn-sync-live-gmail');
    const btnMockGmailSync = document.getElementById('btn-mock-gmail-sync');

    // Results Dashboard Elements
    const resultsEmptyState = document.getElementById('results-empty-state');
    const resultsLoadingState = document.getElementById('results-loading-state');
    const resultsContainer = document.getElementById('results-container');

    const resCandidateName = document.getElementById('res-candidate-name');
    const resFilename = document.getElementById('res-filename');
    const resScoreNum = document.getElementById('res-score-num');
    const scoreCirclePath = document.getElementById('score-circle-path');
    const resModeTag = document.getElementById('res-mode-tag');

    const statMatched = document.getElementById('stat-matched');
    const statPartial = document.getElementById('stat-partial');
    const statMissing = document.getElementById('stat-missing');
    const statGrounded = document.getElementById('stat-grounded');

    const fieldsTableBody = document.getElementById('fields-table-body');
    const fitItemsList = document.getElementById('fit-items-list');
    const shortlistTableBody = document.getElementById('shortlist-table-body');
    const gmailTableBody = document.getElementById('gmail-table-body');
    const jsonViewer = document.getElementById('json-viewer');

    const tabItems = document.querySelectorAll('.tab-item');
    const tabPanes = document.querySelectorAll('.tab-pane');
    const tabBtnShortlist = document.getElementById('tab-btn-shortlist');
    const tabBtnGmail = document.getElementById('tab-btn-gmail');
    const tabBadgeFit = document.getElementById('tab-badge-fit');
    const tabBadgeShortlist = document.getElementById('tab-badge-shortlist');
    const tabBadgeGmail = document.getElementById('tab-badge-gmail');

    // Top Filter Elements
    const topButtons = document.querySelectorAll('.top-btn');
    const selectMinScore = document.getElementById('select-min-score');
    const shortlistSummaryCaption = document.getElementById('shortlist-summary-caption');
    const gmailTopButtons = document.querySelectorAll('.gmail-top-btn');

    // Evidence Modal Elements
    const evidenceModal = document.getElementById('evidence-modal');
    const btnCloseModal = document.getElementById('btn-close-modal');
    const btnModalOk = document.getElementById('btn-modal-ok');
    const modalFieldId = document.getElementById('modal-field-id');
    const modalCategory = document.getElementById('modal-category');
    const modalStatusBadge = document.getElementById('modal-status-badge');
    const modalSection = document.getElementById('modal-section');
    const modalValue = document.getElementById('modal-value');
    const modalEvidenceText = document.getElementById('modal-evidence-text');
    const modalReasonText = document.getElementById('modal-reason-text');

    // State Variables
    let selectedFiles = [];
    let currentProfile = null;
    let currentShortlist = [];
    let currentGmailApplicants = [];
    let activeTopLimit = 10;
    let activeMinScore = 0;
    let activeGmailTopLimit = 10;

    // Role Preset Templates
    const PRESETS = {
        swe: "Software Engineer\nRequirements:\n- Strong proficiency in Python, SQL, PostgreSQL, Docker\n- Experience with REST APIs and Backend Integration\n- Bachelor's or Master's degree (B.Tech, BS, MS) in Computer Science or related field\n- Understanding of Cloud infrastructure (AWS / GCP)",
        fullstack: "Full-Stack Developer\nRequirements:\n- Experience building web applications with HTML5, CSS3, JavaScript\n- Backend development using Python or Node.js\n- Experience with Firebase, MySQL, or PostgreSQL databases\n- Degree in Computer Science or Engineering (B.Tech / B.E)",
        data: "Data Engineer / Analyst\nRequirements:\n- Proficiency in SQL databases and Python data processing\n- Experience with Data Mining, ETL, or Cloud storage\n- Degree in Mathematics, Computer Science, or Engineering\n- Certifications in Data Science, AWS, or NPTEL recognized programs"
    };

    // Mode Switcher (File vs Gmail)
    function setIngestionMode(mode) {
        if (mode === 'gmail') {
            btnModeGmail.classList.add('active');
            btnModeFile.classList.remove('active');
            panelGmailSync.classList.add('active');
            panelFileUpload.classList.remove('active');
        } else {
            btnModeFile.classList.add('active');
            btnModeGmail.classList.remove('active');
            panelFileUpload.classList.add('active');
            panelGmailSync.classList.remove('active');
        }
    }

    if (btnModeFile) btnModeFile.addEventListener('click', () => setIngestionMode('file'));
    if (btnModeGmail) btnModeGmail.addEventListener('click', () => setIngestionMode('gmail'));
    if (navGmailTrigger) {
        navGmailTrigger.addEventListener('click', (e) => {
            e.preventDefault();
            setIngestionMode('gmail');
            document.getElementById('ingestion-card').scrollIntoView({ behavior: 'smooth' });
        });
    }

    // Google App Password Accordion
    if (btnHelpAppPwd && gmailHelpAccordion) {
        btnHelpAppPwd.addEventListener('click', () => {
            gmailHelpAccordion.classList.toggle('hidden');
        });
    }

    // Preset Role Buttons
    document.querySelectorAll('[data-preset]').forEach(btn => {
        btn.addEventListener('click', () => {
            const key = btn.getAttribute('data-preset');
            if (PRESETS[key]) {
                jdInput.value = PRESETS[key];
            }
        });
    });

    // Sample Resume Buttons
    document.querySelectorAll('[data-sample]').forEach(btn => {
        btn.addEventListener('click', () => {
            const sampleType = btn.getAttribute('data-sample');
            let filename = "Vishnu_Vardhan_Resume_Org.pdf";
            if (sampleType === 'saranya') filename = "saranya_resume.pdf";
            if (sampleType === 'john') filename = "resume.txt";

            if (!jdInput.value.trim()) jdInput.value = PRESETS.swe;
            setIngestionMode('file');
            runMockDemoSimulation();
        });
    });

    // Hero Quick Load Sample Button
    const btnHeroSample = document.getElementById('btn-hero-load-sample');
    if (btnHeroSample) {
        btnHeroSample.addEventListener('click', () => {
            if (!jdInput.value.trim()) jdInput.value = PRESETS.swe;
            runMockDemoSimulation();
            document.getElementById('studio').scrollIntoView({ behavior: 'smooth' });
        });
    }

    // Nav Demo Button
    const navBtnDemo = document.getElementById('nav-btn-demo');
    if (navBtnDemo) {
        navBtnDemo.addEventListener('click', () => {
            if (!jdInput.value.trim()) jdInput.value = PRESETS.swe;
            runMockDemoSimulation();
            document.getElementById('studio').scrollIntoView({ behavior: 'smooth' });
        });
    }

    const btnEmptySample = document.getElementById('btn-empty-load-sample');
    if (btnEmptySample) {
        btnEmptySample.addEventListener('click', () => {
            if (!jdInput.value.trim()) jdInput.value = PRESETS.swe;
            runMockDemoSimulation();
        });
    }

    // Drag & Drop Handlers
    if (dropzone) {
        dropzone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropzone.classList.add('dragover');
        });

        dropzone.addEventListener('dragleave', () => {
            dropzone.classList.remove('dragover');
        });

        dropzone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropzone.classList.remove('dragover');
            if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                handleFileSelection(e.dataTransfer.files);
            }
        });

        dropzone.addEventListener('click', () => {
            fileInput.click();
        });
    }

    if (fileInput) {
        fileInput.addEventListener('change', () => {
            if (fileInput.files && fileInput.files.length > 0) {
                handleFileSelection(fileInput.files);
            }
        });
    }

    function handleFileSelection(files) {
        for (let i = 0; i < files.length; i++) {
            const f = files[i];
            const ext = f.name.split('.').pop().toLowerCase();
            if (['pdf', 'docx', 'txt'].includes(ext)) {
                if (!selectedFiles.some(existing => existing.name === f.name && existing.size === f.size)) {
                    selectedFiles.push(f);
                }
            }
        }
        updateFilesListUI();
    }

    function updateFilesListUI() {
        if (selectedFiles.length === 0) {
            fileListContainer.classList.add('hidden');
            return;
        }

        fileListContainer.classList.remove('hidden');
        fileCountLabel.textContent = `${selectedFiles.length} file${selectedFiles.length > 1 ? 's' : ''} selected (${selectedFiles.length > 1 ? 'Batch Mode' : 'Single Mode'})`;
        fileItemsList.innerHTML = '';

        selectedFiles.forEach((file, index) => {
            const li = document.createElement('li');
            li.className = 'file-item-chip';
            li.innerHTML = `
                <span>📄 <strong>${escapeHtml(file.name)}</strong> <small style="color:var(--navy-500);">(${(file.size / 1024).toFixed(1)} KB)</small></span>
                <button type="button" class="btn-link-danger" data-remove-file="${index}">&times;</button>
            `;
            fileItemsList.appendChild(li);
        });

        fileItemsList.querySelectorAll('[data-remove-file]').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const idx = parseInt(btn.getAttribute('data-remove-file'), 10);
                selectedFiles.splice(idx, 1);
                updateFilesListUI();
            });
        });
    }

    if (btnClearFiles) {
        btnClearFiles.addEventListener('click', () => {
            selectedFiles = [];
            fileInput.value = '';
            updateFilesListUI();
        });
    }

    // Evaluate File Parse
    if (btnRunParse) {
        btnRunParse.addEventListener('click', () => {
            executeFileParse();
        });
    }

    async function executeFileParse() {
        const jdText = jdInput.value.trim();
        if (!jdText) {
            alert("Please enter a Job Description or select a role template.");
            jdInput.focus();
            return;
        }

        if (selectedFiles.length === 0) {
            alert("Please drop or browse at least one resume file (.pdf, .docx, .txt).");
            return;
        }

        showLoading(true, "Evaluating Resumes...", "Extracting raw text & segmenting candidate sections");

        const formData = new FormData();
        formData.append('jd_text', jdText);
        selectedFiles.forEach(file => {
            formData.append('resumes', file);
        });

        try {
            const response = await fetch('/parse', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) {
                const err = await response.json().catch(() => ({}));
                throw new Error(err.error || `Server returned error ${response.status}`);
            }

            const data = await response.json();
            renderParsedResults(data);
        } catch (err) {
            alert(`Evaluation Failed: ${err.message}`);
            console.error(err);
        } finally {
            showLoading(false);
        }
    }

    // ----------------- GMAIL INBOX SYNC -----------------

    // Live Sync
    if (btnSyncLiveGmail) {
        btnSyncLiveGmail.addEventListener('click', async () => {
            const jdText = jdInput.value.trim();
            if (!jdText) {
                alert("Please enter a Job Description before syncing Gmail.");
                jdInput.focus();
                return;
            }

            const email = gmailEmailInput.value.trim();
            const pwd = gmailPasswordInput.value.trim();
            if (!email || !pwd) {
                alert("Please enter your Recruiter Gmail address and 16-character Google App Password.");
                return;
            }

            showLoading(true, "Connecting to Gmail IMAP...", "Searching unread emails with resume attachments");

            try {
                const response = await fetch('/gmail/sync-and-evaluate', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        email: email,
                        app_password: pwd,
                        jd_text: jdText,
                        search_query: gmailFilterSelect.value,
                        max_emails: parseInt(gmailMaxEmailsInput.value, 10) || 10
                    })
                });

                const data = await response.json();
                if (!response.ok) throw new Error(data.error || "Gmail sync failed");

                if (data.count === 0) {
                    showLoading(false);
                    const runDemo = confirm("No matching emails with PDF/DOCX attachments were found in your inbox.\n\nWould you like to run the Instant Demo Simulation (3 Candidates) to test candidate ranking & grounded extraction?");
                    if (runDemo) {
                        runMockDemoSimulation();
                    }
                    return;
                }

                renderGmailStreamResults(data);
            } catch (err) {
                alert(`Gmail Connection Error: ${err.message}`);
            } finally {
                showLoading(false);
            }
        });
    }

    // Mock Demo Simulation
    if (btnMockGmailSync) {
        btnMockGmailSync.addEventListener('click', () => {
            runMockDemoSimulation();
        });
    }

    async function runMockDemoSimulation() {
        const jdText = jdInput.value.trim() || PRESETS.swe;
        jdInput.value = jdText;

        showLoading(true, "Simulating Candidate Stream...", "Evaluating 3 Applicants against Job Description");

        try {
            const response = await fetch('/gmail/mock-sync', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ jd_text: jdText })
            });

            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "Simulation failed");

            renderGmailStreamResults(data);
        } catch (err) {
            console.error(err);
        } finally {
            showLoading(false);
        }
    }

    function renderGmailStreamResults(data) {
        resultsEmptyState.classList.add('hidden');
        resultsLoadingState.classList.add('hidden');
        resultsContainer.classList.remove('hidden');

        currentGmailApplicants = data.applicants || [];
        tabBtnGmail.classList.remove('hidden');
        tabBadgeGmail.textContent = currentGmailApplicants.length;

        resModeTag.textContent = `GMAIL APPLICANTS STREAM (${currentGmailApplicants.length} CANDIDATES)`;
        const top = currentGmailApplicants[0] || {};
        resCandidateName.textContent = `Top Match: ${top.sender_name || 'Candidate'}`;
        resFilename.textContent = `Application: ${top.subject || 'Software Engineer Application'}`;

        animateScoreRing(top.score || 0);
        renderGmailTable();
        switchTab('tab-gmail');

        jsonViewer.textContent = JSON.stringify(data, null, 2);
    }

    // Gmail Top N Filtering
    gmailTopButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            gmailTopButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const limitStr = btn.getAttribute('data-gtop');
            activeGmailTopLimit = limitStr === 'all' ? 999 : parseInt(limitStr, 10);
            renderGmailTable();
        });
    });

    function renderGmailTable() {
        gmailTableBody.innerHTML = '';
        let list = [...currentGmailApplicants];
        if (activeGmailTopLimit < 999) {
            list = list.slice(0, activeGmailTopLimit);
        }

        list.forEach((item, index) => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>
                    <div style="display:flex; align-items:center; gap:0.5rem;">
                        <strong style="font-size:0.95rem;">${item.score}%</strong>
                        <div class="progress-bar-container" style="width:65px; margin:0; height:6px;">
                            <div class="progress-bar-fill" style="width: ${item.score}%;"></div>
                        </div>
                    </div>
                </td>
                <td>
                    <strong>${escapeHtml(item.sender_name)}</strong>
                    <br><small style="color:var(--navy-500);">${escapeHtml(item.sender_email)}</small>
                </td>
                <td><span style="font-size:0.8rem;">${escapeHtml(item.subject)}</span></td>
                <td><code>${escapeHtml(item.attachment_name)}</code></td>
                <td><small style="color:var(--navy-500);">${escapeHtml(item.date ? item.date.slice(0, 16) : 'Recent')}</small></td>
                <td style="text-align: right;">
                    <button type="button" class="btn-inspect" data-view-applicant="${index}">Inspect Profile</button>
                </td>
            `;
            gmailTableBody.appendChild(tr);
        });

        gmailTableBody.querySelectorAll('[data-view-applicant]').forEach(btn => {
            btn.addEventListener('click', () => {
                const idx = parseInt(btn.getAttribute('data-view-applicant'), 10);
                const chosen = list[idx];
                if (chosen) {
                    renderSingleCandidateProfile(chosen.profile, chosen.attachment_name, chosen.score);
                }
            });
        });
    }

    // ----------------- BATCH TOP N RANKING CONTROLLER -----------------

    topButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            topButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const limitStr = btn.getAttribute('data-top');
            activeTopLimit = limitStr === 'all' ? 999 : parseInt(limitStr, 10);
            renderShortlistTable();
        });
    });

    if (selectMinScore) {
        selectMinScore.addEventListener('change', () => {
            activeMinScore = parseInt(selectMinScore.value, 10) || 0;
            renderShortlistTable();
        });
    }

    function renderShortlistTable() {
        shortlistTableBody.innerHTML = '';
        let filtered = currentShortlist.filter(item => (item.score || 0) >= activeMinScore);

        const totalFiltered = filtered.length;
        if (activeTopLimit < 999) {
            filtered = filtered.slice(0, activeTopLimit);
        }

        if (shortlistSummaryCaption) {
            shortlistSummaryCaption.textContent = `Showing ${filtered.length} of ${currentShortlist.length} candidates (Min score: ${activeMinScore}%)`;
        }

        filtered.forEach((item, index) => {
            const rank = index + 1;
            const fit = item.profile.fit_report || [];
            const m = fit.filter(r => r.match_status === 'MATCHED').length;
            const p = fit.filter(r => r.match_status === 'PARTIAL').length;
            const ms = fit.filter(r => r.match_status === 'MISSING' || r.match_status === 'NOT_FOUND').length;

            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><strong style="color:var(--brand-primary);">#${rank}</strong></td>
                <td>
                    <strong>${escapeHtml(item.filename)}</strong>
                </td>
                <td>
                    <div style="display:flex; align-items:center; gap:0.5rem;">
                        <strong style="font-size:0.95rem;">${item.score}%</strong>
                        <div class="progress-bar-container" style="width:70px; margin:0; height:6px;">
                            <div class="progress-bar-fill" style="width: ${item.score}%;"></div>
                        </div>
                    </div>
                </td>
                <td>
                    <span class="badge-status badge-matched" style="font-size:0.65rem;">${m} Matched</span>
                    <span class="badge-status badge-partial" style="font-size:0.65rem;">${p} Partial</span>
                    <span class="badge-status badge-missing" style="font-size:0.65rem;">${ms} Missing</span>
                </td>
                <td style="text-align: right;">
                    <button type="button" class="btn-inspect" data-view-batch-profile="${index}">Inspect Profile</button>
                </td>
            `;
            shortlistTableBody.appendChild(tr);
        });

        shortlistTableBody.querySelectorAll('[data-view-batch-profile]').forEach(btn => {
            btn.addEventListener('click', () => {
                const idx = parseInt(btn.getAttribute('data-view-batch-profile'), 10);
                const chosen = filtered[idx];
                if (chosen) {
                    renderSingleCandidateProfile(chosen.profile, chosen.filename, chosen.score);
                }
            });
        });
    }

    // ----------------- RESULTS DISPATCHER -----------------

    function renderParsedResults(data) {
        resultsEmptyState.classList.add('hidden');
        resultsLoadingState.classList.add('hidden');
        resultsContainer.classList.remove('hidden');

        if (data.mode === 'batch') {
            currentShortlist = data.shortlist || [];
            tabBtnShortlist.classList.remove('hidden');
            tabBadgeShortlist.textContent = currentShortlist.length;
            resModeTag.textContent = `BATCH EVALUATION (${currentShortlist.length} RESUMES)`;

            const top = currentShortlist[0] || {};
            resCandidateName.textContent = `Top Fit: ${top.filename || 'Candidate'}`;
            resFilename.textContent = `${currentShortlist.length} candidates evaluated against Job Description`;

            animateScoreRing(top.score || 0);
            renderShortlistTable();
            switchTab('tab-shortlist');
        } else {
            currentProfile = data.profile;
            renderSingleCandidateProfile(data.profile, data.filename, data.overall_score);
        }

        jsonViewer.textContent = JSON.stringify(data, null, 2);
    }

    function renderSingleCandidateProfile(profile, filename, score) {
        tabBtnShortlist.classList.add('hidden');
        resModeTag.textContent = "SINGLE CANDIDATE PROFILE";
        resFilename.textContent = filename || "Resume Document";

        const nameField = profile.fields ? profile.fields.find(f => f.field_id === 'FULL-NAME') : null;
        resCandidateName.textContent = (nameField && nameField.status === 'FOUND') ? nameField.value : (filename || "Candidate Profile");

        animateScoreRing(score);

        const fitReport = profile.fit_report || [];
        const matched = fitReport.filter(r => r.match_status === 'MATCHED').length;
        const partial = fitReport.filter(r => r.match_status === 'PARTIAL').length;
        const missing = fitReport.filter(r => r.match_status === 'MISSING' || r.match_status === 'NOT_FOUND').length;
        const groundedCount = (profile.fields || []).filter(f => f.status === 'FOUND').length;

        statMatched.textContent = matched;
        statPartial.textContent = partial;
        statMissing.textContent = missing;
        statGrounded.textContent = `${groundedCount}/${(profile.fields || []).length}`;

        tabBadgeFit.textContent = fitReport.length;

        renderFieldsTable(profile.fields || []);
        renderFitCards(fitReport);
        switchTab('tab-fields');
    }

    function renderFieldsTable(fields) {
        fieldsTableBody.innerHTML = '';
        fields.forEach(f => {
            const tr = document.createElement('tr');
            const isFound = f.status === 'FOUND';
            const statusClass = isFound ? 'badge-found' : 'badge-not-found';
            const valDisplay = isFound ? escapeHtml(f.value || 'None') : `<em style="color:var(--navy-500);">NOT_FOUND (${escapeHtml(f.reason || 'No match')})</em>`;

            tr.innerHTML = `
                <td><code>${escapeHtml(f.field_id)}</code></td>
                <td><span class="badge-category">${escapeHtml(f.category)}</span></td>
                <td><span class="badge-status ${statusClass}">${f.status}</span></td>
                <td><strong>${valDisplay}</strong></td>
                <td>
                    ${isFound ? `
                        <button type="button" class="btn-inspect" data-field-id="${escapeHtml(f.field_id)}">
                            <span>Evidence (${escapeHtml(f.source_section)})</span>
                            🔍
                        </button>
                    ` : `<span style="font-size:0.75rem; color:var(--navy-500);">${escapeHtml(f.reason || 'No text span')}</span>`}
                </td>
            `;
            fieldsTableBody.appendChild(tr);
        });

        fieldsTableBody.querySelectorAll('[data-field-id]').forEach(btn => {
            btn.addEventListener('click', () => {
                const fid = btn.getAttribute('data-field-id');
                const target = fields.find(f => f.field_id === fid);
                if (target) openEvidenceModal(target);
            });
        });
    }

    function renderFitCards(fitReport) {
        fitItemsList.innerHTML = '';
        if (fitReport.length === 0) {
            fitItemsList.innerHTML = `<p style="padding:1rem; text-align:center; color:var(--navy-500);">No fit report available.</p>`;
            return;
        }

        fitReport.forEach(item => {
            let statusClass = 'badge-matched';
            if (item.match_status === 'PARTIAL') statusClass = 'badge-partial';
            if (item.match_status === 'MISSING' || item.match_status === 'NOT_FOUND') statusClass = 'badge-missing';

            const card = document.createElement('div');
            card.className = 'fit-card-row';
            card.innerHTML = `
                <div class="fit-left">
                    <h5>${escapeHtml(item.requirement)}</h5>
                    <p>${escapeHtml(item.explanation)}</p>
                    <span class="fit-ref">📌 Evidence Reference: <code>${escapeHtml(item.evidence_ref || 'N/A')}</code></span>
                </div>
                <div class="fit-right">
                    <span class="badge-status ${statusClass}">${escapeHtml(item.match_status)}</span>
                    <span class="confidence-text">${escapeHtml(item.confidence || 'medium').toUpperCase()} CONFIDENCE</span>
                </div>
            `;
            fitItemsList.appendChild(card);
        });
    }

    function animateScoreRing(targetScore) {
        let current = 0;
        const duration = 600;
        const start = performance.now();

        function updateGauge(now) {
            const progress = Math.min((now - start) / duration, 1);
            const val = Math.round(progress * targetScore);
            resScoreNum.textContent = `${val}%`;

            let color = '#0f766e';
            if (targetScore < 70 && targetScore >= 45) color = '#d97706';
            if (targetScore < 45) color = '#dc2626';

            scoreCirclePath.style.stroke = color;
            scoreCirclePath.setAttribute('stroke-dasharray', `${val}, 100`);

            if (progress < 1) requestAnimationFrame(updateGauge);
        }
        requestAnimationFrame(updateGauge);
    }

    function openEvidenceModal(field) {
        modalFieldId.textContent = field.field_id;
        modalCategory.textContent = field.category;
        modalStatusBadge.textContent = field.status;
        modalStatusBadge.className = `badge-status ${field.status === 'FOUND' ? 'badge-found' : 'badge-not-found'}`;
        modalSection.textContent = field.source_section || 'N/A';
        modalValue.textContent = field.value || 'NOT_FOUND';
        modalEvidenceText.textContent = field.evidence ? `"${field.evidence}"` : "No raw text span captured.";
        modalReasonText.textContent = field.reason || "Extracted based on strict regex and section allowlist rule.";

        evidenceModal.classList.remove('hidden');
    }

    if (btnCloseModal) btnCloseModal.addEventListener('click', () => evidenceModal.classList.add('hidden'));
    if (btnModalOk) btnModalOk.addEventListener('click', () => evidenceModal.classList.add('hidden'));
    if (evidenceModal) {
        evidenceModal.addEventListener('click', (e) => {
            if (e.target === evidenceModal) evidenceModal.classList.add('hidden');
        });
    }

    // Tabs Switcher
    tabItems.forEach(btn => {
        btn.addEventListener('click', () => {
            const targetId = btn.getAttribute('data-tab');
            switchTab(targetId);
        });
    });

    function switchTab(tabId) {
        tabItems.forEach(b => b.classList.toggle('active', b.getAttribute('data-tab') === tabId));
        tabPanes.forEach(c => c.classList.toggle('active', c.id === tabId));
    }

    // Copy JSON
    const btnCopyJson = document.getElementById('btn-copy-json');
    if (btnCopyJson) {
        btnCopyJson.addEventListener('click', () => {
            navigator.clipboard.writeText(jsonViewer.textContent).then(() => {
                const orig = btnCopyJson.textContent;
                btnCopyJson.textContent = "Copied!";
                setTimeout(() => btnCopyJson.textContent = orig, 1400);
            });
        });
    }

    function showLoading(isLoading, title, desc) {
        if (isLoading) {
            resultsEmptyState.classList.add('hidden');
            resultsContainer.classList.add('hidden');
            resultsLoadingState.classList.remove('hidden');

            if (title) document.getElementById('loading-stage-title').textContent = title;
            if (desc) document.getElementById('loading-stage-desc').textContent = desc;
        } else {
            resultsLoadingState.classList.add('hidden');
        }
    }

    function escapeHtml(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }
});
