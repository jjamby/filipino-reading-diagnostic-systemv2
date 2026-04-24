const API_BASE = 'http://localhost:8080/api';
let allResultsData = [];
let isAdminView = false;
let dashChart = null;
let validationErrors = {};

// ── 1. Auth & UI Management ───────────────────────────────────────────────────
function getToken()  { return sessionStorage.getItem('auth_token'); }
function getUser()   { try { return JSON.parse(sessionStorage.getItem('auth_user') || '{}'); } catch(e) { return {}; } }
function clearAuth() { sessionStorage.removeItem('auth_token'); sessionStorage.removeItem('auth_user'); }

function logout() {
    fetch(API_BASE + '/logout', { method: 'POST', headers: authHeaders() })
        .finally(() => { clearAuth(); window.location.replace('login.html'); });
}

function authHeaders() {
    const token = getToken();
    return token
        ? { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token }
        : { 'Content-Type': 'application/json' };
}

function renderUserInfo() {
    const user = getUser();
    const avatar = document.getElementById('userAvatar');
    const name   = document.getElementById('userName');
    const role   = document.getElementById('userRole');
    const adminNav = document.getElementById('adminNavGroup');

    if (avatar) avatar.textContent = (user.username || '?')[0].toUpperCase();
    if (name)   name.textContent   = user.username || 'User';
    if (role)   role.textContent   = user.role     || 'teacher';

    if (adminNav) adminNav.style.display = (user.role === 'admin') ? 'block' : 'none';
}

// ── 2. Fetch Interceptor ──────────────────────────────────────────────────────
(function() {
    const _fetch = window.fetch;

    window.fetch = function(url, options = {}) {
        const token = getToken();

        if (typeof url === 'string' && url.includes('/api/') && token) {
            options.headers = Object.assign({}, options.headers || {}, {
                'Authorization': 'Bearer ' + token,
                'Content-Type': 'application/json'
            });
        }

        return _fetch.call(this, url, options).then(res => {
            if (res.status === 401 && typeof url === 'string' && url.includes('/api/')) {
                console.warn("Session expired. Redirecting to login...");
                clearAuth();
                window.location.replace('login.html');
            }
            return res;
        });
    };
})();

// ── 3. Input Capping & Mastery Badges ─────────────────────────────────────────
function getCappedValue(id) {
    const el = document.getElementById(id);
    if (!el) return 0;
    let val = parseInt(el.value) || 0;
    const max = parseInt(el.getAttribute('max')) || 999;
    const min = parseInt(el.getAttribute('min')) || 0;

    if (val > max) { val = max; el.value = max; }
    if (val < min) { val = min; el.value = min; }
    return val;
}

function updateCompBadges() {
    const classify = (score, total) => {
        const pct = total > 0 ? (score / total) * 100 : 0;
        if (pct >= 75) return { text: 'Mastered', cls: 'badge-mastered' };
        if (pct >= 50) return { text: 'Partial',  cls: 'badge-partial'  };
        return              { text: 'Low',     cls: 'badge-low'      };
    };

    const badges = {
        'badge-vocab':    classify(getCappedValue('vocabScore'),    10),
        'badge-literal':  classify(getCappedValue('literalScore'),  10),
        'badge-infer':    classify(getCappedValue('inferScore'),    10),
        'badge-mainidea': classify(getCappedValue('mainIdeaScore'), 10),
    };

    const wpm = getCappedValue('fluencyScore');
    badges['badge-fluency'] = wpm >= 100
        ? { text: 'Mastered', cls: 'badge-mastered' }
        : wpm >= 70
            ? { text: 'Partial', cls: 'badge-partial' }
            : { text: 'Low',     cls: 'badge-low'     };

    Object.entries(badges).forEach(([id, state]) => {
        const el = document.getElementById(id);
        if (el) {
            el.textContent = state.text;
            el.className   = `result-comp-badge ${state.cls}`;
        }
    });
}

// ── 4. Assessment Logic ───────────────────────────────────────────────────────
function isAssessViewActive() {
    // Check multiple possible field names across old and new form versions
    return !!(
        document.getElementById('lastName') ||
        document.getElementById('firstName') ||
        document.getElementById('gstScore')   // fallback: GST field always present in assess view
    );
}


function buildAssessmentData() {
    const lastName  = document.getElementById('lastName')?.value?.trim()  || '';
    const firstName = document.getElementById('firstName')?.value?.trim() || '';

    const behaviors = Array.from(
        document.querySelectorAll('input[name="reading_behaviors"]:checked')
    ).map(cb => cb.value);

    // ── Word Reading ──────────────────────────────────────────────────────────
    // Safety Denominator: Prevent division by zero glitches
    const wordRawScore = getCappedValue('wordRecScore') || getCappedValue('wordReadingScore') || 0;
    const wordMaxRaw   = parseInt(document.getElementById('wordRecScore')?.getAttribute('max') || document.getElementById('wordReadingScore')?.getAttribute('max') || '20');
    const wordMax      = Math.max(wordMaxRaw, 1); // Safety: minimum 1 to prevent /0
    const wordPct      = wordMax > 0 ? (wordRawScore / wordMax) * 100 : 0;

    // ── Comprehension ─────────────────────────────────────────────────────────
    // Support both old split fields and new vocabulary-based fields
    const vocab      = getCappedValue('vocabScore')    || getCappedValue('vocab')    || 0;
    const lit        = getCappedValue('literalScore')  || getCappedValue('compLiteral')      || 0;
    const inf        = getCappedValue('inferScore')    || getCappedValue('compInferential')   || 0;
    const mainIdea   = getCappedValue('mainIdeaScore') || getCappedValue('mainIdeaIdentification') || 0;
    const crit       = getCappedValue('compCritical')  || 0;

    
    const rawSum  = vocab + lit + inf + mainIdea + crit;
    const totalItems = 40;
    const compPct = totalItems > 0 ? (Math.min(rawSum, totalItems) / totalItems) * 100 : 0;

    // ── Visual Warning for 0 Items ───────────────────────────────────────────
    const warningEl = document.getElementById('compItemsWarning');
    if (wordMax === 1 || totalItems === 1) {
        if (warningEl) {
            warningEl.style.display = 'block';
            warningEl.textContent = '⚠️ Warning: Total items set to 0. Percentages may not be accurate.';
        }
    } else {
        if (warningEl) warningEl.style.display = 'none';
    }

    const readingModeOral = document.getElementById('readingModeOral');
    const sectionEl       = document.getElementById('section');

    const miscueFields = [
        'miscueSub', 'miscueOmission', 'miscueInsertion', 'miscueRepetition',
        'miscueSelfcorr', 'miscueMispronunciation', 'miscueTransposition', 'miscueReversal'
    ];
    const miscueDbFields = [
        'miscue_substitutions', 'miscue_omissions', 'miscue_insertions', 'miscue_repetitions',
        'miscue_self_corrections', 'miscue_mispronunciations', 'miscue_transpositions', 'miscue_reversals'
    ];
    const miscueData = {};
    miscueFields.forEach((field, i) => {
        miscueData[miscueDbFields[i]] = getCappedValue(field);
    });

    return {
        student_name:      `${lastName}, ${firstName}`,
        section:           sectionEl?.value || '',
        gst_score:         getCappedValue('gstScore'),
        vocab_score:      vocab,
        literal_score:    lit,
        infer_score:     inf,
        main_idea_score: mainIdea,
        word_reading_pct:  parseFloat(wordPct.toFixed(2)),
        comprehension_pct: parseFloat(compPct.toFixed(2)),
        reading_type:      (readingModeOral?.checked) ? 'Oral' : 'Silent',
        reading_behaviors: behaviors,
        speed_wpm:         getCappedValue('fluencyScore'),
        teacher_comments:  document.getElementById('teacher_comments')?.value || '',
        ...miscueData
    };
}

let diagnosisTimeout;


function updateResult() {
    // 1. CLEAR OLD TIMER: This prevents the "Slow Loading" lag by waiting for the user to finish typing
    clearTimeout(diagnosisTimeout);

    // 2. LOCAL UI UPDATE: Update the Mastered/Partial badges immediately (no server needed for this)
    updateCompBadges(); 

    // 3. SET NEW TIMER: Wait 500ms after the last keypress before calling the server
    diagnosisTimeout = setTimeout(() => {
        if (!isAssessViewActive()) return;

        const data = buildAssessmentData();

        // GST Visual Feedback
        const conf = document.getElementById('resultConfidence');
        if (conf) {
            if (data.gst_score >= 14) {
                conf.innerHTML = `<span style="color:var(--green); font-weight:600;">★ Screening Passed (${data.gst_score}/20)</span>`;
            } else if (data.gst_score > 0) {
                conf.innerHTML = `<span style="color:var(--red); font-weight:600;">⚠ Detailed Assessment Required (GST: ${data.gst_score}/20)</span>`;
            } else {
                conf.textContent = "Enter scores to generate diagnosis";
            }
        }

        // 4. API CALL: Fetch the DB-Based Diagnosis
        fetch(API_BASE + '/assess?save=false', {
            method: 'POST',
            headers: authHeaders(),
            body: JSON.stringify(data)
        })
        .then(res => {
            if (!res.ok) throw new Error(`Server error: ${res.status}`);
            return res.json();
        })
        .then(resp => {
            if (!resp.success) return;
            const d = resp.diagnosis;

            // Update Reading Level Text and Color
            const lvlEl = document.getElementById('resultLevel');
            if (lvlEl) {
                lvlEl.textContent = d.reading_level;
                lvlEl.className = `result-level-value ${d.reading_level.toLowerCase()}`;
            }

            // Update Recommendations (Including Dynamic Drills from the Manual)
            const recoList = document.getElementById('recoList');
            if (recoList) {
                recoList.innerHTML = d.all_recommendations.length
                    ? d.all_recommendations.map(r => `<li>${r}</li>`).join('')
                    : '<li class="reco-empty">No recommendations generated.</li>';
            }

            // Update the "Why this Diagnosis" Engine Explanation
            const explBox = document.getElementById('explanationBox');
            const explList = document.getElementById('explanationList');
            if (explBox && explList) {
                explBox.style.display = 'block';
                explList.innerHTML = d.explanation.map(e => `<li>${e}</li>`).join('');
            }
        })
        .catch(err => console.error('Diagnosis Fetch Failed:', err));
    }, 500); // 500ms delay to keep the app snappy
}

// ── 4b. Save Result ───────────────────────────────────────────────────────────
function saveResult() {
    const validation = validateAllNumberInputs();
    if (validation.hasError) {
        alert('Please fix the following errors before saving:\n\n• ' + validation.errorMessages.join('\n• '));
        return;
    }

    const data = buildAssessmentData();

    // Basic guard: require a student name before saving
    if (!data.student_name || data.student_name.trim() === ',') {
        alert('Please enter the student\'s first and last name before saving.');
        return;
    }
    if (!data.section) {
        alert('Please select a section before saving.');
        return;
    }

    fetch(API_BASE + '/assess?save=true', {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify(data)
    })
    .then(res => res.ok ? res.json() : res.json().then(err => { throw new Error(err.error || `Server ${res.status}`); }))
    .then(resp => {
        if (resp.success) {
            showSaveConfirmation(data.student_name, resp.diagnosis);
        } else {
            console.error('Save failed:', resp.error);
            alert('Save failed: ' + (resp.error || 'Unknown error'));
        }
    })
    .catch(err => {
        console.error('Save error:', err);
        alert('Save failed: ' + err.message);
    });
}

// ── 5. Dashboard ──────────────────────────────────────────────────────────────
function loadDashboard() {
    const sectionDropdown = document.getElementById('dashSectionFilter');
    const section = sectionDropdown ? sectionDropdown.value : '';

    let url = API_BASE + '/dashboard';
    if (section) url += '?section=' + encodeURIComponent(section);

    const banner = document.getElementById('validationBanner');
    if (banner) banner.innerHTML = '<span>Refreshing ' + (section || 'All') + ' Data...</span>';

    fetch(url, { headers: authHeaders() })
    .then(res => {
        if (!res.ok) throw new Error('Server Error');
        return res.json();
    })
    .then(data => {
        const stats = data.stats   || {};
        const comps = data.competencies || {};
        const val   = data.validation  || { accuracy: 0, total: 0 };
        const total = stats.total_students || 0;

        const updateCard = (cls, cardVal, label) => {
            const el = document.querySelector(`.stat-card.${cls}`);
            if (!el) return;
            el.querySelector('.stat-value').textContent = cardVal || 0;
            const pct = (total > 0 && cls !== 'gold') ? Math.round((cardVal / total) * 100) : null;
            el.querySelector('.stat-sub').textContent = pct !== null ? `${pct}% of class` : label;
        };
        updateCard('gold',  total,              section ? `Section: ${section}` : 'All Sections');
        updateCard('green', stats.independent,  'Independent');
        updateCard('blue',  stats.instructional, 'Instructional');
        updateCard('red',   stats.frustration,  'Frustration');

        const updateBar = (id, barVal) => {
            const p = document.getElementById('pct-' + id);
            const b = document.getElementById('bar-' + id);
            if (p) p.textContent    = (barVal || 0) + '%';
            if (b) b.style.width    = (barVal || 0) + '%';
        };
        updateBar('literal', comps.literal_comprehension);
        updateBar('word',    comps.word_recognition);
        updateBar('vocab',   comps.fluency);

        document.getElementById('avgWordReading').textContent  = (stats.avg_word_reading   || 0) + '%';
        document.getElementById('avgComprehension').textContent = (stats.avg_comprehension || 0) + '%';
        document.getElementById('histCount').textContent        = stats.historical_count   || 0;
        document.getElementById('liveCount').textContent        = stats.live_count         || 0;

        if (banner) {
            banner.className = 'validation-banner validation-banner-success';
            banner.innerHTML = `<span style="font-size:12px;">Engine Accuracy: <strong>${val.accuracy}%</strong> (${val.total} records validated)</span>`;
        }

        renderDashChart(stats.independent || 0, stats.instructional || 0, stats.frustration || 0);
        renderRecentTable(data.recent_assessments || []);
    })
    .catch(err => {
        console.error("Dashboard Load Failed:", err);
        if (banner) {
            banner.className = 'validation-banner validation-banner-danger';
            banner.innerHTML = '<span>Error loading data. Is the server running?</span>';
        }
    });
}

const updateBar = (id, barVal) => {
    const pct = barVal || 0;
    const p = document.getElementById('pct-' + id);
    const b = document.getElementById('bar-' + id);
    if (p) {
        p.textContent = pct + '%';
        p.className = `comp-pct ${pct >= 75 ? 'green-text' : pct >= 50 ? 'orange-text' : 'red-text'}`;
    }
    if (b) {
        b.style.width = pct + '%';
        b.className = `comp-bar-fill ${pct >= 75 ? 'fill-green' : pct >= 50 ? 'fill-orange' : 'fill-red'}`;
    }
};

function renderDashChart(ind, ins, fru) {
    const ctx = document.getElementById('dashChart');
    const legendWrap = document.getElementById('dashThresholdLegend');
    console.log('renderDashChart called:', ind, ins, fru, 'ctx:', ctx, 'Chart:', typeof Chart);
    if (!ctx || typeof Chart === 'undefined') {
        console.error('Chart.js not loaded or canvas missing');
        return;
    }
    if (dashChart) dashChart.destroy();

    const total = ind + ins + fru;
    const passingPct = total > 0 ? Math.round(((ind + ins) / total) * 100) : 0;
    const thresholdPct = 50;

    dashChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['Independent', 'Instructional', 'Frustration'],
            datasets: [{
                data: [ind, ins, fru],
                backgroundColor: ['#7ae8b0', '#7ab8e8', '#e87a7a'],
                borderWidth: 0
            }]
        },
        options: {
            cutout: '85%',
            maintainAspectRatio: false,
            rotation: -90,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            const val = context.raw;
                            const pct = total > 0 ? Math.round((val / total) * 100) : 0;
                            return ` ${context.label}: ${val} (${pct}%)`;
                        }
                    }
                }
            }
        },
        plugins: [{
            id: 'centerText',
            afterDatasetsDraw: (chart) => {
                const chartArea = chart.chartArea;
                if (!chartArea) return;
                
                const centerX = (chartArea.left + chartArea.right) / 2;
                const centerY = (chartArea.top + chartArea.bottom) / 2;
                
                const ctx = chart.ctx;
                ctx.save();
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                
                // Main percentage - larger and darker
                ctx.font = "bold 28px 'Playfair Display'";
                ctx.fillStyle = "#1e293b";
                ctx.fillText(passingPct + "%", centerX, centerY - 16);

                // PASSING label
                ctx.font = "600 10px 'DM Sans'";
                ctx.fillStyle = "#059669";
                ctx.fillText("PASSING", centerX, centerY + 6);

                // Requirements - smaller but dark enough to read
                ctx.font = "500 7px 'DM Sans'";
                ctx.fillStyle = "#475569";
                ctx.fillText("GST≥14  Word≥90%  Comp≥59%", centerX, centerY + 20);
                ctx.restore();
            }
        }, {
            id: 'thresholdLine',
            afterDatasetsDraw: (chart) => {
                const chartArea = chart.chartArea;
                if (!chartArea) return;
                
                const cx = (chartArea.left + chartArea.right) / 2;
                const cy = (chartArea.top + chartArea.bottom) / 2;
                const radius = Math.min(chartArea.right - chartArea.left, chartArea.bottom - chartArea.top) / 2;
                const cutout = 0.85;
                const outerRadius = radius;
                const innerRadius = radius * cutout;

                const thresholdAngle = -Math.PI / 2 + (thresholdPct / 100) * 2 * Math.PI;

                const x1 = cx + Math.cos(thresholdAngle) * innerRadius;
                const y1 = cy + Math.sin(thresholdAngle) * innerRadius;
                const x2 = cx + Math.cos(thresholdAngle) * outerRadius;
                const y2 = cy + Math.sin(thresholdAngle) * outerRadius;
                
                const ctx = chart.ctx;
                ctx.save();
                ctx.beginPath();
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.strokeStyle = '#e87a7a';
                ctx.lineWidth = 2;
                ctx.stroke();
                ctx.restore();
            }
        }]
    });

    if (legendWrap) {
        legendWrap.innerHTML = `
            <div style="display:flex;justify-content:center;gap:12px;font-size:9px;margin-top:4px;">
                <span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:#7ae8b0;margin-right:3px;"></span>Independent</span>
                <span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:#7ab8e8;margin-right:3px;"></span>Instructional</span>
                <span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:#e87a7a;margin-right:3px;"></span>Frustration</span>
            </div>`;
    }
}

function filterDashboard() { loadDashboard(); }
window.filterDashboard = filterDashboard;

function renderRecentTable(list) {
    const tbody = document.getElementById('recentAssessments');
    if (!tbody) return;

    if (!list || list.length === 0) {
        tbody.innerHTML = '<tr><td colspan="4" style="text-align:center; padding:20px; color:var(--text-dim);">No live assessments found for this section.</td></tr>';
        return;
    }

    tbody.innerHTML = list.map(a => {
        const name    = a.student_name || a.student_id || "Unknown";
        const level   = a.reading_level || "Unknown";
        const date    = a.created_at ? new Date(a.created_at).toLocaleDateString() : "—";
        const section = a.section || "—";
        return `
            <tr>
                <td><strong>${name}</strong></td>
                <td><span class="level-pill ${level.toLowerCase()}"><span class="level-dot"></span>${level}</span></td>
                <td class="weak-cell">${section}</td>
                <td class="weak-cell">${date}</td>
            </tr>
        `;
    }).join('');
}

// ── 6. Results Table ──────────────────────────────────────────────────────────
function loadResults() {
    fetch(API_BASE + '/results', { headers: authHeaders() })
    .then(res => res.json())
    .then(data => {
        console.log('Results API response:', data);
        if (data.results && data.results.length > 0) {
            console.log('First result sample:', JSON.stringify(data.results[0], null, 2));
        }
        allResultsData = data.results || [];
        isAdminView = !!(allResultsData[0]?.logged_by);
        applyResultsFilters();
    });
}

function applyResultsFilters() {
    const search  = document.getElementById('resSearch')  ? document.getElementById('resSearch').value.toLowerCase() : '';
    const section = document.getElementById('resSection') ? document.getElementById('resSection').value : '';
    const source  = document.getElementById('resSource')  ? document.getElementById('resSource').value  : '';
    const level   = document.getElementById('resLevel')   ? document.getElementById('resLevel').value   : '';
    const dateF   = document.getElementById('resDate')    ? document.getElementById('resDate').value    : '';
    const user    = getUser();
    const isAdmin = user.role === 'admin';

    const filtered = allResultsData.filter(r => {
        if (search  && !r.student_id.toLowerCase().includes(search)) return false;
        if (section && r.section       !== section) return false;
        if (source  && r.source        !== source)  return false;
        if (level   && r.reading_level !== level)   return false;
        if (dateF && r.created_at) {
            const rDate = new Date(r.created_at);
            const now   = new Date();
            if (dateF === 'week'  && (now - rDate) > 7  * 24 * 60 * 60 * 1000) return false;
            if (dateF === 'month' && (now - rDate) > 30 * 24 * 60 * 60 * 1000) return false;
        }
        return true;
    });

    const tbody = document.getElementById('resultsTableBody');
    if (!tbody) return;

    if (filtered.length === 0) {
        tbody.innerHTML = '<tr><td colspan="9" style="text-align:center;padding:40px;">No matching records found.</td></tr>';
    } else {
        tbody.innerHTML = filtered.map((r, i) => `
            <tr class="result-row" onclick="toggleDetail('detail-${i}')">
                <td><span class="expand-icon" id="icon-detail-${i}">▶</span> ${r.student_id}</td>
                <td>${r.section}</td>
                <td><span class="level-badge level-${r.reading_level.toLowerCase()}">${r.reading_level}</span></td>
                <td>${r.word_reading_pct}%</td>
                <td>${r.comprehension_pct}%</td>
                <td>${r.reading_type}</td>
                <td><span class="src-badge ${r.source.startsWith('hist') ? 'hist' : 'live'}">${r.source.split('-')[0]}</span></td>
                <td>${r.created_at ? new Date(r.created_at).toLocaleDateString() : '—'}</td>
                <td>${r.gst_score}/20</td>
                ${isAdmin ? `<td>${r.logged_by || '—'}</td>` : ''}
            </tr>
            <tr id="detail-${i}" style="display:none;"><td colspan="${isAdmin ? 10 : 9}">${buildDetailPanel(r)}</td></tr>
        `).join('');
    }

    const loggedByHeader = document.getElementById('th-logged-by');
    if (loggedByHeader) loggedByHeader.style.display = isAdmin ? 'table-cell' : 'none';

    const countEl = document.getElementById('resultsCount');
    if (countEl) countEl.textContent = `Showing ${filtered.length} of ${allResultsData.length} records`;
}

function buildDetailPanel(r) {
    const actionPlan  = Array.isArray(r.action_plan)  ? r.action_plan  : [];
    const explanation = Array.isArray(r.explanation)  ? r.explanation  : [];
    const comments    = r.teacher_comments && r.teacher_comments.trim() !== "" ? r.teacher_comments : "No observations recorded.";

    const miscueFields = ['miscue_substitutions', 'miscue_omissions', 'miscue_insertions', 'miscue_repetitions', 'miscue_self_corrections', 'miscue_mispronunciations', 'miscue_transpositions', 'miscue_reversals'];
    const miscueLabels = ['Substitutions', 'Omissions', 'Insertions', 'Repetitions', 'Self-Corrections', 'Mispronunciations', 'Transpositions', 'Reversals'];
    const miscueData = miscueFields.map((f, i) => {
        const val = parseInt(r[f]) || 0;
        return { label: miscueLabels[i], value: val };
    });
    const hasMiscueData = miscueData.some(m => m.value > 0);

    const behaviorsRaw = r.reading_behaviors;
    let behaviors = [];
    if (Array.isArray(behaviorsRaw)) {
        behaviors = behaviorsRaw;
    } else if (behaviorsRaw && typeof behaviorsRaw === 'string' && behaviorsRaw.trim() !== '') {
        try {
            behaviors = JSON.parse(behaviorsRaw);
        } catch (e) {
            behaviors = behaviorsRaw.split(',').map(s => s.trim()).filter(s => s);
        }
    }
    const behaviorLabels = {
        'word_by_word': 'Word-by-Word Reading',
        'finger_pointing': 'Finger-Pointing/Tracking',
        'monotonous': 'Monotonous Tone',
        'disregards_punctuation': 'Disregards Punctuation',
        'inaudible': 'Voice Hardly Audible',
        'tension': 'Tension/Anxiety',
        'repetition': 'Excessive Repetition',
        'self_correction': 'Self-Corrections'
    };

    // Main scores from saved data
    const mainScores = [
        { label: 'GST (Screening)', value: r.gst_score || 0, max: 20 },
        { label: 'Word Rec', value: r.word_reading_pct || 0, max: 100, unit: '%' },
        { label: 'Comp Score', value: r.comprehension_pct || 0, max: 100, unit: '%' },
        { label: 'WPM (Fluency)', value: r.speed_wpm || 0, max: null }
    ];

    return `
    <div class="detail-panel">
        <div class="detail-grid">
            <div class="detail-section" style="grid-column: 1 / -1;">
                <div class="detail-title">📊 Assessment Scores</div>
                <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px;font-size:12px;">
                    ${mainScores.map(s => `<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 10px;background:var(--surface2);border-radius:4px;gap:12px;"><span style="color:var(--text-muted);font-size:11px;white-space:nowrap;">${s.label}</span><strong style="color:var(--text);white-space:nowrap;">${s.value}${s.unit || (s.max ? ' / ' + s.max : '')}</strong></div>`).join('')}
                </div>
            </div>
            ${hasMiscueData ? `
            <div class="detail-section">
                <div class="detail-title">📝 Miscue Analysis</div>
                <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:6px;font-size:12px;">
                    ${miscueData.map(m => `<div style="display:flex;justify-content:space-between;padding:4px 8px;background:var(--surface2);border-radius:4px;"><span>${m.label}</span><strong>${m.value}</strong></div>`).join('')}
                </div>
            </div>` : ''}
            ${behaviors.length > 0 || comments ? `
            <div style="display:flex;gap:20px;">
                ${behaviors.length > 0 ? `
                <div class="detail-section" style="flex:0 0 auto;">
                    <div class="detail-title">📋 Reading Behaviors</div>
                    <div style="display:flex;flex-wrap:wrap;gap:6px;font-size:11px;">
                        ${behaviors.map(b => `<span style="padding:4px 10px;background:rgba(122,184,232,0.15);border:1px solid rgba(122,184,232,0.3);border-radius:12px;color:var(--accent2);">${behaviorLabels[b] || b}</span>`).join('')}
                    </div>
                </div>` : ''}
                ${comments ? `
                <div class="detail-section" style="flex:1;">
                    <div class="detail-title">📝 Observations</div>
                    <p style="font-size:12.5px; color:var(--text-muted); white-space: pre-wrap;">${comments}</p>
                </div>` : ''}
            </div>` : ''}
            <div class="detail-section" style="grid-column: 1 / -1;">
                <div class="detail-title">Action Plan</div>
                <ul class="detail-reco-list">
                    ${actionPlan.length > 0
                        ? actionPlan.map(item => `<li>${item}</li>`).join('')
                        : '<li style="border:none; color:var(--text-dim)">No recommendations available.</li>'}
                </ul>
            </div>
            ${explanation.length > 0 ? `
            <div class="detail-section" style="grid-column: 1 / -1;">
                <div class="detail-title">Explanation</div>
                <ul class="detail-reco-list">
                    ${explanation.map(e => `<li>${e}</li>`).join('')}
                </ul>
            </div>` : ''}
        </div>
    </div>`;
}

function toggleDetail(id) {
    const row  = document.getElementById(id);
    const icon = document.getElementById('icon-' + id);
    if (!row) return;
    const isHidden = row.style.display === 'none';
    row.style.display = isHidden ? 'table-row' : 'none';
    if (icon) icon.textContent = isHidden ? '▼' : '▶';
}

// ── 7. UI Helpers ─────────────────────────────────────────────────────────────
function clearForm() {
    document.querySelectorAll('input[type="number"]').forEach(i => i.value = 0);
    document.querySelectorAll('input[type="text"]').forEach(i => i.value = "");
    const ta = document.getElementById('teacher_comments');
    if (ta) ta.value = "";
    document.querySelectorAll('input[name="reading_behaviors"]').forEach(cb => cb.checked = false);
}

function enforceStrictLimits() {
    const numberInputs = document.querySelectorAll('input[type="number"]');
    numberInputs.forEach(input => {
        input.addEventListener('input', function() {
            const max = parseInt(this.getAttribute('max'));
            const min = parseInt(this.getAttribute('min')) || 0;
            
            let val = this.value;
            
            if (val === '' || val === '-') {
                clearInputError(this);
                return;
            }
            
            if (!/^-?\d+$/.test(val)) {
                showInputError(this, 'Numbers only');
                this.value = this.value.replace(/[^\d-]/g, '');
                return;
            }
            
            let numVal = parseInt(val);
            
            if (isNaN(numVal)) {
                showInputError(this, 'Invalid number');
                return;
            }
            
            if (!isNaN(max) && numVal > max) {
                this.value = max;
                showInputError(this, `Max: ${max}`);
                setTimeout(() => clearInputError(this), 1500);
                return;
            }
            
            if (numVal < min) {
                this.value = min;
                showInputError(this, `Min: ${min}`);
                setTimeout(() => clearInputError(this), 1500);
                return;
            }
            
            clearInputError(this);
        });
        
        input.addEventListener('blur', function() {
            if (this.value === '' || this.value === '-') {
                const min = parseInt(this.getAttribute('min')) || 0;
                this.value = min;
            }
            clearInputError(this);
        });
    });
}

function showInputError(input, message) {
    clearInputError(input);
    input.style.borderColor = 'var(--red)';
    input.style.backgroundColor = 'rgba(232,122,122,0.1)';
    
    let errorEl = input.parentElement.querySelector('.input-error-msg');
    if (!errorEl) {
        errorEl = document.createElement('div');
        errorEl.className = 'input-error-msg';
        errorEl.style.cssText = 'font-size:10px;color:var(--red);margin-top:2px;';
        input.parentElement.appendChild(errorEl);
    }
    errorEl.textContent = message;
}

function clearInputError(input) {
    input.style.borderColor = '';
    input.style.backgroundColor = '';
    const errorEl = input.parentElement?.querySelector('.input-error-msg');
    if (errorEl) errorEl.remove();
}

function validateAllNumberInputs() {
    const numberInputs = document.querySelectorAll('input[type="number"]');
    let hasError = false;
    let errorMessages = [];
    
    numberInputs.forEach(input => {
        const max = parseInt(input.getAttribute('max'));
        const min = parseInt(input.getAttribute('min')) || 0;
        const val = parseInt(input.value);
        const label = input.id || input.closest('.score-item')?.querySelector('label')?.textContent || 'Field';
        
        if (isNaN(val)) {
            hasError = true;
            showInputError(input, 'Required');
            errorMessages.push(`${label}: Invalid value`);
        } else if (val > max) {
            hasError = true;
            showInputError(input, `Max: ${max}`);
            errorMessages.push(`${label}: Exceeds max (${max})`);
        } else if (val < min) {
            hasError = true;
            showInputError(input, `Min: ${min}`);
            errorMessages.push(`${label}: Below min (${min})`);
        }
    });
    
    return { hasError, errorMessages };
}

function showSaveConfirmation(name, diag) {
    const conf    = document.getElementById('save-confirmation');
    const overlay = document.getElementById('save-overlay');
    if (!conf || !overlay) return;

    document.getElementById('saved-student-name').textContent  = name || 'Unknown';
    document.getElementById('saved-priority').textContent      = diag.priority || '—';

    const levelEl = document.getElementById('saved-reading-level');
    levelEl.textContent = diag.reading_level;
    levelEl.className   = 'level-' + diag.reading_level.toLowerCase();

    const listEl = document.getElementById('saved-reco-list');
    const recos  = diag.all_recommendations || [];
    listEl.innerHTML = recos.length > 0
        ? recos.map(r => `<li>${r}</li>`).join('')
        : '<li>No specific recommendations generated.</li>';

    conf.style.display    = 'block';
    overlay.style.display = 'block';
}

function hideSaveConfirmation() {
    const conf    = document.getElementById('save-confirmation');
    const overlay = document.getElementById('save-overlay');
    if (conf)    conf.style.display    = 'none';
    if (overlay) overlay.style.display = 'none';
}

function updateMiscueSectionVisibility() {
    const isOral      = document.getElementById('readingModeOral') && document.getElementById('readingModeOral').checked;
    const miscueSec   = document.getElementById('miscueSection');
    const behaviorSec = document.getElementById('behaviorSection');

    if (isOral) {
        if (miscueSec)   miscueSec.style.display   = 'block';
        if (behaviorSec) behaviorSec.style.display = 'block';
    } else {
        if (miscueSec)   miscueSec.style.display   = 'none';
        if (behaviorSec) behaviorSec.style.display = 'none';

        document.querySelectorAll('input[name="reading_behaviors"]').forEach(cb => cb.checked = false);

        ['miscueSub','miscueOmission','miscueInsertion','miscueRepetition',
         'miscueSelfcorr','miscueMispronunciation','miscueTransposition','miscueReversal']
        .forEach(id => { const el = document.getElementById(id); if (el) el.value = 0; });
    }
}

// ── 8. Navigation ─────────────────────────────────────────────────────────────
function switchView(viewId, el) {
    const user = getUser();
    if (viewId === 'admin' && user.role !== 'admin') {
        alert("Access Denied.");
        return;
    }
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));

    const target = document.getElementById('view-' + viewId);
    if (target) target.classList.add('active');

    // Use data-view attribute for reliable targeting
    const navItem = document.querySelector(`.nav-item[data-view="${viewId}"]`);
    if (navItem) navItem.classList.add('active');
    else if (el) el.classList.add('active');

    if (viewId === 'dashboard') loadDashboard();
    if (viewId === 'results')   loadResults();
    if (viewId === 'admin')     loadAdminPanel();
}

// ── 9. Initialization ─────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', function() {
    renderUserInfo();
    updateMiscueSectionVisibility();
    populateAllSectionDropdowns();
    initSpinners();
    enforceStrictLimits();
    updateCompBadges();
    updateResult();
    

    if (isAssessViewActive()) {
        updateCompBadges();
        updateResult();
        document.querySelectorAll('input, select, textarea').forEach(el => {
            el.addEventListener('input',  updateResult);
            el.addEventListener('change', updateResult);
        });
    }


    document.querySelectorAll('input, select, textarea').forEach(el => {
        el.addEventListener('input',  updateResult);
        el.addEventListener('change', updateResult);
    });

    switchView('dashboard');
});

// ── 10. Spinners ──────────────────────────────────────────────────────────────
function initSpinners() {
    document.querySelectorAll('.spinner-btn').forEach(btn => {
        btn.addEventListener('click', function(e) {
            e.preventDefault();

            const input = this.closest('.score-row').querySelector('input[type="number"]');
            if (!input) return;

            const isUp = this.textContent.trim() === '▲';
            const max  = parseInt(input.getAttribute('max')) || 999;
            const min  = parseInt(input.getAttribute('min')) || 0;
            let val    = parseInt(input.value) || 0;

            if (isUp  && val < max) val++;
            else if (!isUp && val > min) val--;

            input.value = val;
            input.dispatchEvent(new Event('input', { bubbles: true }));
        });
    });
}

// ── 11. Section Dropdowns ─────────────────────────────────────────────────────
function populateAllSectionDropdowns() {
    fetch(API_BASE + '/sections', { headers: authHeaders() })
    .then(res => res.json())
    .then(data => {
        const sections = data.sections || [];
        const targets  = ['dashSectionFilter', 'resSection', 'sectionProfileSelect'];

        targets.forEach(id => {
            const el = document.getElementById(id);
            if (!el) return;

            const firstLabel = el.options[0] ? el.options[0].text : "Select...";
            el.innerHTML = `<option value="">${firstLabel}</option>`;

            sections.forEach(s => {
                const opt = document.createElement('option');
                opt.value = s;
                opt.textContent = s;
                el.appendChild(opt);
            });
        });
    })
    .catch(err => console.error('Error fetching sections:', err));
}

// ── 12. Section Profile ───────────────────────────────────────────────────────
function renderSectionProfile(d) {
    const content = document.getElementById('sectionProfileContent');
    const dist    = d.distribution || {};
    const total   = d.total || 0;
    const miscueTotals = d.miscue_totals || {};
    const behaviorCounts = d.behavior_counts || {};

    const getPct = (val) => total > 0 ? Math.round((val / total) * 100) : 0;

    const miscueLabels = ['Substitutions', 'Omissions', 'Insertions', 'Repetitions', 'Self-Corrections', 'Mispronunciations', 'Transpositions', 'Reversals'];
    const miscueKeys = ['substitutions', 'omissions', 'insertions', 'repetitions', 'self_corrections', 'mispronunciations', 'transpositions', 'reversals'];
    const hasMiscue = miscueKeys.some(k => (miscueTotals[k] || 0) > 0);

    const behaviorLabels = {
        'word_by_word': 'Word-by-Word',
        'finger_pointing': 'Finger-Pointing',
        'monotonous': 'Monotonous',
        'disregards_punctuation': 'Disregards Punct.',
        'inaudible': 'Inaudible',
        'tension': 'Tension',
        'repetition': 'Excess Repetition',
        'self_correction': 'Self-Corrections'
    };
    const behaviorCountsVal = behaviorCounts || {};
    const behaviorKeys = Object.keys(behaviorLabels);
    const hasAnyBehavior = behaviorKeys.some(k => (behaviorCountsVal[k] || 0) > 0);

    content.innerHTML = `
        <div class="sp-stats">
            <div class="sp-card gold">
                <div class="sp-label">Total Students</div>
                <div class="sp-val">${total}</div>
            </div>
            <div class="sp-card green">
                <div class="sp-label">Independent</div>
                <div class="sp-val">${dist.Independent || 0}</div>
                <div class="sp-sub">${getPct(dist.Independent)}% of class</div>
            </div>
            <div class="sp-card blue">
                <div class="sp-label">Instructional</div>
                <div class="sp-val">${dist.Instructional || 0}</div>
                <div class="sp-sub">${getPct(dist.Instructional)}% of class</div>
            </div>
            <div class="sp-card red">
                <div class="sp-label">Frustration</div>
                <div class="sp-val">${dist.Frustration || 0}</div>
                <div class="sp-sub">${getPct(dist.Frustration)}% of class</div>
            </div>
        </div>
        ${hasMiscue ? `
        <div class="sp-module" style="margin-top:20px; border-left: 5px solid #e8c97a;">
            <div class="sp-module-title">📝 Class Miscue Analysis</div>
            <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:10px;">
                ${miscueKeys.map((key, i) => `
                    <div style="background:var(--surface2);padding:8px 12px;border-radius:6px;text-align:center;">
                        <div style="font-size:11px;color:var(--text-muted);">${miscueLabels[i]}</div>
                        <div style="font-size:16px;font-weight:600;color:var(--accent);">${miscueTotals[key] || 0}</div>
                    </div>
                `).join('')}
            </div>
        </div>` : ''}
        ${hasAnyBehavior ? `
        <div class="sp-module" style="margin-top:20px; border-left: 5px solid #7ab8e8;">
            <div class="sp-module-title">📋 Common Reading Behaviors</div>
            <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px;">
                ${behaviorKeys.filter(k => (behaviorCountsVal[k] || 0) > 0).map(key => `
                    <div style="background:rgba(122,184,232,0.12);padding:6px 14px;border-radius:16px;font-size:12px;color:var(--accent2);border:1px solid rgba(122,184,232,0.25);">
                        ${behaviorLabels[key]}: <strong>${behaviorCountsVal[key]}</strong>
                    </div>
                `).join('')}
            </div>
        </div>` : ''}
        <div class="sp-module" style="margin-top:20px; border-left: 5px solid var(--accent);">
            <div class="sp-module-title">📋 ${d.summary_title || 'Class Recommendation'}</div>
            <ul class="sp-reco-list">
                ${d.collective_recommendations.map(r => `<li>${r}</li>`).join('')}
            </ul>
        </div>
        <div class="sp-chart-wrap"><canvas id="sectionChart"></canvas></div>
    `;

    setTimeout(() => {
        const ctx = document.getElementById('sectionChart');
        if (ctx) {
            new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: ['Independent', 'Instructional', 'Frustration'],
                    datasets: [{
                        data: [dist.Independent, dist.Instructional, dist.Frustration],
                        backgroundColor: ['#7ae8b0', '#7ab8e8', '#e87a7a']
                    }]
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }
            });
        }
    }, 100);
}

function fetchSectionProfile() {
    const section = document.getElementById('sectionProfileSelect').value;
    if (!section) { alert("Please select a section first."); return; }

    const content = document.getElementById('sectionProfileContent');
    content.innerHTML = '<p style="padding:20px; color:var(--text-muted);">Loading section data...</p>';

    fetch(`${API_BASE}/section-profile?section=${encodeURIComponent(section)}`, { headers: authHeaders() })
    .then(res => res.json())
    .then(d => {
        if (d.error) {
            content.innerHTML = `<p style="color:var(--red); padding:20px;">${d.error}</p>`;
            return;
        }
        renderSectionProfile(d);
    });
}

// ── 13. Admin Panel ───────────────────────────────────────────────────────────
let allAdminUsers = [];

function loadAdminPanel() {
    const user = getUser();
    if (user.role !== 'admin') return;

    const userTable = document.getElementById('adminUsersBody');
    if (userTable) userTable.innerHTML = '<tr><td colspan="5" style="text-align:center;padding:20px;">Loading users...</td></tr>';

    fetch(API_BASE + '/users', { headers: authHeaders() })
    .then(res => res.json())
    .then(data => {
        allAdminUsers = data.users || [];
        const statEl = document.getElementById('adminStatUsers');
        if (statEl) statEl.textContent = allAdminUsers.length;
        renderAdminUsers(allAdminUsers);
    })
    .catch(err => console.error('Admin users error:', err));

    fetch(API_BASE + '/results', { headers: authHeaders() })
    .then(res => res.json())
    .then(data => {
        const results = data.results || [];
        const hist    = results.filter(r => r.source === 'historical').length;
        const live    = results.filter(r => r.source === 'engine-diagnosed').length;
        const hEl = document.getElementById('adminStatHist');
        const lEl = document.getElementById('adminStatLive');
        if (hEl) hEl.textContent = hist;
        if (lEl) lEl.textContent = live;
    })
    .catch(err => console.error('Admin stats error:', err));
}

function renderAdminUsers(users) {
    const tbody = document.getElementById('adminUsersBody');
    if (!tbody) return;

    if (users.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;padding:20px;">No users found.</td></tr>';
        return;
    }

    tbody.innerHTML = users.map(u => {
        const date     = u.created_at ? new Date(u.created_at).toLocaleDateString() : '—';
        const fullName = [u.first_name, u.last_name].filter(Boolean).join(' ') || '—';
        const roleCls  = u.role === 'admin' ? 'admin' : 'teacher';
        return `
            <tr>
                <td><strong>${u.username || '—'}</strong></td>
                <td>${fullName}</td>
                <td class="weak-cell">${u.email || '—'}</td>
                <td><span class="role-pill ${roleCls}">${u.role || 'teacher'}</span></td>
                <td class="weak-cell">${date}</td>
            </tr>
        `;
    }).join('');
}

function filterAdminUsers() {
    const q = (document.getElementById('adminUserSearch')?.value || '').toLowerCase();
    const filtered = allAdminUsers.filter(u =>
        (u.username   || '').toLowerCase().includes(q) ||
        (u.email      || '').toLowerCase().includes(q) ||
        (u.first_name || '').toLowerCase().includes(q) ||
        (u.last_name  || '').toLowerCase().includes(q)
    );
    renderAdminUsers(filtered);
}



// ── Global Exports ─────────────────────────────────────────────────────────────
window.switchView                    = switchView;
window.updateMiscueSectionVisibility = updateMiscueSectionVisibility;
window.saveResult                    = saveResult;
window.clearForm                     = clearForm;
window.logout                        = logout;
window.toggleDetail                  = toggleDetail;
window.hideSaveConfirmation          = hideSaveConfirmation;
window.applyResultsFilters           = applyResultsFilters;
window.fetchSectionProfile           = fetchSectionProfile;
window.loadAdminPanel                = loadAdminPanel;
window.filterAdminUsers              = filterAdminUsers;