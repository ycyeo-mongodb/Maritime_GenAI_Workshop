const API = '';
let network = null;
let currentScenario = null;
let filterOptions = null;
let currentPage = 1;
let lastFlaggedResults = null;

const NODE_COLORS = {
    Document: '#00ed64', Reference_Number: '#00ed64',
    Party: '#3b82f6', Vessel: '#f59e0b', Port: '#06b6d4',
    Clause: '#8b5cf6', Legal_Term: '#8b5cf6', Financial_Term: '#ec4899',
    Cargo: '#84cc16', Insurance: '#f97316', Regulation: '#a855f7',
    Unknown: '#6b7280',
};

const TYPE_LABELS = {
    charter_party: 'Charter Party', bill_of_lading: 'Bill of Lading',
    marine_insurance: 'Insurance', letter_of_indemnity: 'Letter of Indemnity',
};

function nodeColor(type) { return NODE_COLORS[type] || '#6b7280'; }
function nodeSize(type) {
    if (['Vessel','Party','Insurance'].includes(type)) return 22;
    if (['Port','Cargo','Legal_Term'].includes(type)) return 16;
    if (type === 'Document') return 10;
    return 13;
}

// ─── STATUS ────────────────────────────────────────────────────────────────────
async function checkStatus() {
    try {
        const data = await api('/api/status');
        const badge = document.getElementById('status-badge');
        const btn = document.getElementById('btn-generate');
        if (data.mongodb) {
            badge.textContent = `MongoDB Connected`;
            badge.className = 'badge badge-connected';
            btn.disabled = false;
            if (data.documents > 0) {
                loadStats();
                loadDocuments();
                loadFilters();
                // Delay graph render slightly to ensure layout is computed
                setTimeout(() => loadGraphOverview(), 300);
                btn.textContent = `Regenerate (${data.documents.toLocaleString()} docs exist)`;
            }
        } else {
            badge.textContent = 'MongoDB Error';
            badge.className = 'badge badge-error';
        }
    } catch (e) {
        document.getElementById('status-badge').textContent = 'Server Offline';
        document.getElementById('status-badge').className = 'badge badge-error';
    }
}

// ─── STATS ─────────────────────────────────────────────────────────────────────
async function loadStats() {
    const data = await api('/api/stats');
    document.getElementById('stats-bar').style.display = 'flex';
    document.getElementById('stat-docs').textContent = data.documents.toLocaleString();
    document.getElementById('stat-entities').textContent = data.graph_entities.toLocaleString();
    document.getElementById('stat-rels').textContent = data.relationships.total.toLocaleString();
    document.getElementById('stat-vessels').textContent = data.unique_counts.vessels;
    document.getElementById('stat-parties').textContent = data.unique_counts.parties;
    document.getElementById('stat-ports').textContent = data.unique_counts.ports;
    document.getElementById('stat-query-time').textContent = data.query_time_ms + 'ms';
}

// ─── GENERATE ──────────────────────────────────────────────────────────────────
async function generateData() {
    showLoading('Generating 10,000 maritime documents...', 'Building knowledge graph with entities & relationships in MongoDB');
    try {
        const data = await api('/api/generate', 'POST');
        hideLoading();
        loadStats();
        loadDocuments();
        loadGraphOverview();
        loadFilters();
        document.getElementById('btn-generate').textContent = `Regenerate (${data.documents_generated.toLocaleString()} docs)`;
    } catch (e) {
        hideLoading();
        alert('Generation failed: ' + e.message);
    }
}

// ─── FILTERS ───────────────────────────────────────────────────────────────────
async function loadFilters() {
    filterOptions = await api('/api/filters');
}

// ─── DOCUMENTS ─────────────────────────────────────────────────────────────────
async function loadDocuments(page = 1) {
    currentPage = page;
    const docType = document.getElementById('filter-type').value;
    let url = `/api/documents?page=${page}&limit=20`;
    if (docType) url += `&doc_type=${docType}`;

    const data = await api(url);
    document.getElementById('doc-total').textContent = `${data.total.toLocaleString()} total · ${data.query_time_ms}ms`;

    const list = document.getElementById('doc-list');
    list.innerHTML = data.documents.map(d => `
        <div class="doc-item" onclick="openDocument('${d._id}')">
            <div>
                <span class="doc-type-badge ${d.type}">${TYPE_LABELS[d.type] || d.type}</span>
                <span class="doc-ref">${d._id}</span>
            </div>
            <div class="doc-meta">${d.vessel || ''} · ${d.loading_port || ''} → ${d.discharge_port || ''}</div>
        </div>
    `).join('');

    const pag = document.getElementById('doc-pagination');
    if (data.pages > 1) {
        let html = '';
        const start = Math.max(1, page - 3);
        const end = Math.min(data.pages, page + 3);
        if (start > 1) html += `<button class="btn btn-sm" onclick="loadDocuments(1)">1</button>`;
        for (let i = start; i <= end; i++) {
            html += `<button class="btn btn-sm ${i === page ? 'active' : ''}" onclick="loadDocuments(${i})">${i}</button>`;
        }
        if (end < data.pages) html += `<button class="btn btn-sm" onclick="loadDocuments(${data.pages})">${data.pages}</button>`;
        pag.innerHTML = html;
    } else {
        pag.innerHTML = '';
    }
}

let currentDocId = null;
let currentDocParagraphs = null;
let editingIdx = null;
let impactDebounce = null;

async function openDocument(docId) {
    const data = await api(`/api/documents/${docId}/paragraphs`);
    currentDocId = docId;
    currentDocParagraphs = data.paragraphs;
    editingIdx = null;

    document.getElementById('graph-view').style.display = 'none';
    const paraView = document.getElementById('doc-paragraph-view');
    paraView.style.display = 'flex';
    paraView.style.flexDirection = 'column';
    paraView.style.height = '100%';

    document.getElementById('doc-para-title').textContent = `${data.title} — ${data._id}`;
    document.getElementById('doc-para-hint').textContent = 'Click any paragraph to edit it';

    renderParagraphs();

    document.querySelectorAll('.doc-item').forEach(el => el.classList.remove('active'));

    document.getElementById('right-panel-title').textContent = 'Impact Warning';
    document.getElementById('results-container').innerHTML = `
        <div class="results-empty">
            <p style="font-size:13px;"><strong>Click any paragraph</strong> to start editing.</p>
            <p style="font-size:11px;color:var(--text-3);margin-top:8px;">
                When you edit text, the system will warn you which other contracts and paragraphs are affected.
            </p>
        </div>
    `;
}

function renderParagraphs() {
    const container = document.getElementById('doc-paragraphs');
    const docTitle = document.getElementById('doc-para-title').textContent;

    let paraHtml = currentDocParagraphs.map((p, i) => {
        const text = p.text;
        const isHeader = /^[A-Z][A-Z0-9 .&,\-—─()\/]+$/.test(text.trim()) && text.trim().length < 80;
        const isDocHeader = i <= 2 && (text.includes('Reference:') || text.includes('─') || /^[A-Z ]{8,}$/.test(text.trim()));

        if (isDocHeader && i === 0) return '';
        if (isDocHeader) return '';

        if (i === editingIdx) {
            return `<div class="para-item editing" data-idx="${i}" onclick="event.stopPropagation()">
                <textarea class="para-editor" id="para-editor-${i}" oninput="onParagraphEdit(${i})">${escapeHtml(text)}</textarea>
            </div>`;
        }

        if (isHeader) {
            return `<div class="para-item" data-idx="${i}" onclick="startEditing(${i})">
                <div class="para-section-title">${escapeHtml(text)}</div>
            </div>`;
        }

        return `<div class="para-item" data-idx="${i}" onclick="startEditing(${i})">${escapeHtml(text)}</div>`;
    }).join('');

    const headerLine = currentDocParagraphs[0]?.text || '';
    const metaLine = currentDocParagraphs.length > 1 ? currentDocParagraphs[1]?.text || '' : '';

    container.innerHTML = `<div class="doc-page">
        <div class="doc-page-header">
            <h2>${escapeHtml(headerLine)}</h2>
            <div class="doc-page-meta">${escapeHtml(metaLine)}</div>
        </div>
        ${paraHtml}
    </div>`;

    if (editingIdx !== null) {
        const ta = document.getElementById(`para-editor-${editingIdx}`);
        if (ta) { ta.focus(); ta.style.height = ta.scrollHeight + 'px'; }
    }
}

function startEditing(idx) {
    if (editingIdx === idx) return;
    editingIdx = idx;
    renderParagraphs();

    document.getElementById('doc-para-hint').textContent = `Editing Clause ${idx + 1} — type to see impact warnings`;

    const para = currentDocParagraphs[idx];
    runImpactCheck(idx, para.text);
}

function onParagraphEdit(idx) {
    const ta = document.getElementById(`para-editor-${idx}`);
    if (!ta) return;
    ta.style.height = 'auto';
    ta.style.height = ta.scrollHeight + 'px';

    clearTimeout(impactDebounce);
    impactDebounce = setTimeout(() => {
        runImpactCheck(idx, ta.value);
    }, 600);
}

async function runImpactCheck(idx, text) {
    const el = document.getElementById('results-container');
    el.innerHTML = `<div class="warn-loading"><div class="spinner-sm"></div> Checking cross-document impact...</div>`;
    document.getElementById('right-panel-title').textContent = 'Impact Warning';

    try {
        const data = await api('/api/paragraph-impact', 'POST', {
            document_id: currentDocId,
            paragraph_index: idx,
            paragraph_text: text,
        });
        lastFlaggedResults = data;
        renderWarning(data);
    } catch (e) {
        el.innerHTML = `<div class="warn-error">Impact check failed: ${escapeHtml(e.message)}</div>`;
    }
}

function renderWarning(data) {
    const el = document.getElementById('results-container');
    const totalParas = data.flagged_documents.reduce((s, d) => s + d.total_matches, 0);
    let html = '';

    if (data.total_flagged > 0) {
        html += `<div class="warn-banner">
            <div class="warn-banner-icon">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
                    <path d="M12 2L1 21h22L12 2z" fill="rgba(239,68,68,0.15)" stroke="#ef4444" stroke-width="1.5"/>
                    <path d="M12 9v4M12 17h.01" stroke="#ef4444" stroke-width="2" stroke-linecap="round"/>
                </svg>
            </div>
            <div class="warn-banner-text">
                <strong>Editing this clause will affect ${totalParas} paragraph${totalParas !== 1 ? 's' : ''} across ${data.total_flagged} document${data.total_flagged !== 1 ? 's' : ''}</strong>
                <span>The following contracts reference the same entities and clauses. Review before saving.</span>
            </div>
        </div>`;
    } else {
        html += `<div class="warn-banner safe">
            <div class="warn-banner-icon">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="12" r="10" fill="rgba(0,237,100,0.12)" stroke="#00ed64" stroke-width="1.5"/>
                    <path d="M8 12l3 3 5-5" stroke="#00ed64" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
            </div>
            <div class="warn-banner-text">
                <strong>No cross-document impact detected</strong>
                <span>This clause can be edited independently.</span>
            </div>
        </div>`;
        el.innerHTML = html;
        return;
    }

    html += `<div class="warn-meta">
        <span class="time-badge">${data.query_time_ms}ms</span>
        <span>${data.total_related_docs_scanned} docs scanned via graph</span>
        ${data.vector_matches_found > 0 ? `<span class="vector-badge">+ ${data.vector_matches_found} via $vectorSearch</span>` : ''}
    </div>`;

    data.flagged_documents.forEach(fdoc => {
        const typeLabel = TYPE_LABELS[fdoc.document_type] || fdoc.document_type;
        html += `<div class="warn-doc">
            <div class="warn-doc-header" onclick="this.parentElement.classList.toggle('collapsed')">
                <div class="warn-doc-left">
                    <span class="doc-type-badge ${fdoc.document_type}">${typeLabel}</span>
                    <strong>${fdoc.document_id}</strong>
                    ${fdoc.same_voyage ? '<span class="warn-same-voyage">Same Voyage</span>' : ''}
                </div>
                <div class="warn-doc-right">
                    <span class="warn-para-count">${fdoc.total_matches} clause${fdoc.total_matches !== 1 ? 's' : ''} affected</span>
                    <svg class="warn-chevron" width="14" height="14" viewBox="0 0 14 14"><path d="M4 5.5L7 8.5L10 5.5" stroke="currentColor" stroke-width="1.5" fill="none"/></svg>
                </div>
            </div>
            <div class="warn-doc-paras">`;

        fdoc.matching_paragraphs.forEach(mp => {
            const src = mp.match_source || 'graph';
            const matchItems = [...(mp.matched_entities||[]), ...(mp.matched_references||[]), ...(mp.matched_terms||[])];
            const sourceTag = src === 'vector'
                ? `<span class="source-tag vector">$vectorSearch ${mp.vector_score ? (mp.vector_score * 100).toFixed(0) + '%' : ''}</span>`
                : src === 'both'
                ? `<span class="source-tag both">graph + vector ${mp.vector_score ? (mp.vector_score * 100).toFixed(0) + '%' : ''}</span>`
                : `<span class="source-tag graph">$graphLookup</span>`;

            html += `<div class="warn-para ${src === 'vector' ? 'vector-match' : ''}">
                <div class="warn-para-header">
                    <span class="warn-para-label">Clause ${mp.paragraph_index + 1}</span>
                    ${sourceTag}
                </div>
                ${matchItems.length > 0 ? `<div class="warn-para-shared">shared: ${matchItems.join(', ')}</div>` : ''}
                <div class="warn-para-text">${highlightMatches(escapeHtml(mp.paragraph_text), mp)}</div>
            </div>`;
        });

        html += `</div></div>`;
    });

    // AI recommendation button
    html += `<div class="warn-ai-section">
        <button id="btn-ai-analyze" class="btn btn-ai-warn" onclick="runAgentAnalysis()">
            Get AI Recommendation
            <span class="btn-ai-sub">LangGraph + Bedrock Claude 4 — analyzes risk and suggests actions</span>
        </button>
        <div id="ai-analysis-result"></div>
    </div>`;

    el.innerHTML = html;
}

function backToGraph() {
    document.getElementById('doc-paragraph-view').style.display = 'none';
    document.getElementById('graph-view').style.display = '';
    currentDocId = null;
    currentDocParagraphs = null;
    editingIdx = null;
    document.getElementById('right-panel-title').textContent = 'Analysis Results';
}

function highlightMatches(text, matchData) {
    const allTerms = [
        ...matchData.matched_references,
        ...matchData.matched_entities,
        ...matchData.matched_terms,
    ];
    let result = text;
    allTerms.forEach(term => {
        const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        result = result.replace(new RegExp(`(${escaped})`, 'gi'), '<mark style="background:rgba(0,237,100,0.2);color:#00ed64;padding:0 2px;border-radius:2px;">$1</mark>');
    });
    return result;
}

// ─── AI AGENT ──────────────────────────────────────────────────────────────────
async function runAgentAnalysis() {
    if (!currentDocId || !currentDocParagraphs || !lastFlaggedResults) return;

    const btn = document.getElementById('btn-ai-analyze');
    btn.disabled = true;
    btn.innerHTML = 'Analyzing with Claude 4...<span class="btn-ai-sub">Calling Bedrock via LangGraph agent</span>';

    const idx = editingIdx !== null ? editingIdx : 0;
    const ta = document.getElementById(`para-editor-${idx}`);
    const text = ta ? ta.value : currentDocParagraphs[idx].text;

    try {
        const data = await api('/api/agent/analyze', 'POST', {
            document_id: currentDocId,
            paragraph_index: idx,
            paragraph_text: text,
            flagged_results: lastFlaggedResults,
        });
        renderAgentAnalysis(data);
    } catch (e) {
        document.getElementById('ai-analysis-result').innerHTML =
            `<div class="warn-error">AI analysis failed: ${escapeHtml(e.message)}</div>`;
    }

    btn.disabled = false;
    btn.innerHTML = 'Get AI Recommendation<span class="btn-ai-sub">LangGraph + Bedrock Claude 4 — analyzes risk and suggests actions</span>';
}

function renderAgentAnalysis(data) {
    const el = document.getElementById('ai-analysis-result');
    const s = data.sections || {};
    let html = '';

    html += `<div class="ai-card">
        <div class="ai-card-header">
            <h3>AI Contract Impact Analysis</h3>
            <div class="ai-meta">
                <span class="time-badge">${data.query_time_ms}ms</span>
                <span class="ai-model-badge">${data.model}</span>
            </div>
        </div>`;

    if (s.risk_assessment) {
        html += `<div class="ai-section risk">
            <h4>Risk Assessment</h4>
            <div class="ai-section-body">${formatAnalysisText(s.risk_assessment)}</div>
        </div>`;
    }

    if (s.clause_dependencies) {
        html += `<div class="ai-section deps">
            <h4>Clause Dependencies</h4>
            <div class="ai-section-body">${formatAnalysisText(s.clause_dependencies)}</div>
        </div>`;
    }

    if (s.recommended_actions) {
        html += `<div class="ai-section actions">
            <h4>Recommended Actions</h4>
            <div class="ai-section-body">${formatAnalysisText(s.recommended_actions)}</div>
        </div>`;
    }

    if (!s.risk_assessment && !s.clause_dependencies && !s.recommended_actions && data.analysis) {
        html += `<div class="ai-section">
            <div class="ai-section-body">${formatAnalysisText(data.analysis)}</div>
        </div>`;
    }

    html += `<div class="ai-footer">
        <span>Powered by <strong>LangGraph</strong> + <strong>MongoDB Checkpointer</strong></span>
        <span class="ai-thread">Thread: ${data.thread_id ? data.thread_id.substring(0, 8) : '?'}...</span>
    </div>`;

    html += '</div>';
    el.innerHTML = html;
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function formatAnalysisText(text) {
    let html = escapeHtml(text);
    // Bold markdown-like **text**
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    // Highlight document IDs
    html = html.replace(/((?:CP|BL|MI|LOI|LC|BG)-\d{4}-\d{4})/g, '<span class="ai-doc-ref">$1</span>');
    // Line breaks
    html = html.replace(/\n/g, '<br>');
    return html;
}

// ─── GRAPH ─────────────────────────────────────────────────────────────────────
async function loadGraphOverview() {
    try {
        const data = await api('/api/graph/overview?sample_size=250');
        renderGraph(data.nodes, data.edges);
        showGraphInfo(`Overview: ${data.nodes.length} entities, ${data.edges.length} relationships`, data.query_time_ms);
    } catch (e) {
        console.error('Failed to load graph overview:', e);
    }
}

async function loadEntityGraph(entityName) {
    const depth = document.getElementById('graph-depth').value;
    showLoading('Running $graphLookup...', `Traversing ${depth} hops from "${entityName}"`);
    try {
        const data = await api(`/api/graph/entity/${encodeURIComponent(entityName)}?depth=${depth}`);
        hideLoading();
        renderGraph(data.nodes, data.edges);
        showGraphInfo(
            `"${entityName}" → ${data.total_connected} connected entities (depth ${depth})`,
            data.query_time_ms
        );
        showPipelineResult(data.pipeline_used);
        return data;
    } catch (e) {
        hideLoading();
        alert('Entity not found: ' + entityName);
    }
}

function renderGraph(nodesData, edgesData) {
    const container = document.getElementById('graph-container');
    container.innerHTML = '';
    // vis-network needs explicit pixel dimensions
    const rect = container.getBoundingClientRect();
    if (rect.height < 100) {
        container.style.height = '500px';
    }

    const nodes = new vis.DataSet(nodesData.map(n => ({
        id: n.id,
        label: n.label.length > 28 ? n.label.substring(0, 25) + '...' : n.label,
        title: `${n.label}\nType: ${n.type}\nDocuments: ${n.doc_count || '?'}${n.hops !== undefined ? '\nHops: ' + n.hops : ''}`,
        color: { background: nodeColor(n.type), border: nodeColor(n.type), highlight: { background: '#fff', border: nodeColor(n.type) } },
        font: { color: '#e0e0e0', size: n.is_root ? 14 : 10, bold: n.is_root ? true : false },
        size: n.is_root ? 30 : nodeSize(n.type),
        shape: n.is_root ? 'star' : (['Vessel','Party','Insurance'].includes(n.type) ? 'dot' : 'dot'),
        borderWidth: n.is_root ? 3 : 1.5,
        opacity: n.hops !== undefined ? Math.max(0.4, 1 - n.hops * 0.25) : 1,
    })));

    const edges = new vis.DataSet(edgesData.map((e, i) => ({
        id: i, from: e.from, to: e.to, label: e.label,
        color: { color: '#2a2f42', highlight: '#00ed64', opacity: 0.5 },
        font: { color: '#4a5060', size: 7, strokeWidth: 0 },
        arrows: { to: { enabled: true, scaleFactor: 0.4 } },
        smooth: { type: 'continuous' },
    })));

    network = new vis.Network(container, { nodes, edges }, {
        physics: {
            forceAtlas2Based: { gravitationalConstant: -35, centralGravity: 0.004, springLength: 130, springConstant: 0.02, damping: 0.4 },
            solver: 'forceAtlas2Based',
            stabilization: { iterations: 120 },
        },
        interaction: { hover: true, tooltipDelay: 200, zoomView: true, dragView: true },
        nodes: { borderWidth: 1.5, shadow: { enabled: true, color: 'rgba(0,0,0,0.2)', size: 4 } },
        edges: { width: 1.2 },
    });

    document.getElementById('graph-legend').style.display = 'flex';

    network.on('doubleClick', params => {
        if (params.nodes.length > 0) loadEntityGraph(params.nodes[0]);
    });
}

function showGraphInfo(text, timeMs) {
    document.getElementById('graph-info').style.display = 'flex';
    document.getElementById('graph-info-text').textContent = text;
    document.getElementById('graph-info-time').textContent = timeMs + 'ms';
}

function showPipelineResult(pipeline) {
    const code = document.getElementById('pipeline-code');
    code.textContent = JSON.stringify(pipeline, null, 2);
    code.style.display = 'block';
}

// ─── ENTITY SEARCH ─────────────────────────────────────────────────────────────
async function searchEntities() {
    const q = document.getElementById('entity-search').value.trim();
    if (!q) return;
    const data = await api(`/api/graph/search?q=${encodeURIComponent(q)}`);
    const el = document.getElementById('entity-results');
    el.innerHTML = data.results.map(r => `
        <div class="entity-item" onclick="loadEntityGraph('${r._id.replace(/'/g, "\\'")}')">
            <span>${r._id}</span>
            <span class="entity-type">${r.type}</span>
        </div>
    `).join('');
}

// ─── SCENARIOS ─────────────────────────────────────────────────────────────────
function selectScenario(scenario) {
    currentScenario = scenario;
    document.querySelectorAll('.scenario-btn').forEach(b => b.classList.remove('active'));
    document.querySelector(`[data-scenario="${scenario}"]`).classList.add('active');

    const paramsEl = document.getElementById('scenario-params');
    const label = document.getElementById('scenario-param-label');
    const select = document.getElementById('scenario-param-select');

    if (!filterOptions) { loadFilters().then(() => selectScenario(scenario)); return; }

    paramsEl.style.display = 'block';
    select.innerHTML = '';

    if (scenario === 'vessel_impact') {
        label.textContent = 'Select Vessel:';
        filterOptions.vessels.forEach(v => select.innerHTML += `<option value="${v}">${v}</option>`);
    } else if (scenario === 'port_closure') {
        label.textContent = 'Select Port:';
        filterOptions.ports.forEach(p => select.innerHTML += `<option value="${p}">${p}</option>`);
    } else if (scenario === 'company_clause_change') {
        label.textContent = 'Select Company:';
        filterOptions.parties.forEach(p => select.innerHTML += `<option value="${p}">${p}</option>`);
    } else if (scenario === 'insurance_trace') {
        label.textContent = 'Select Insurer:';
        filterOptions.insurers.forEach(i => select.innerHTML += `<option value="${i}">${i}</option>`);
    }
}

async function runScenario() {
    if (!currentScenario) return;
    const param = document.getElementById('scenario-param-select').value;

    showLoading('Running scenario...', `Executing $graphLookup across 10K documents`);
    try {
        const data = await api('/api/scenario', 'POST', { scenario: currentScenario, parameter: param });
        hideLoading();
        renderScenarioResults(data);
        loadEntityGraph(param);
    } catch (e) {
        hideLoading();
        alert('Scenario failed: ' + e.message);
    }
}

function renderScenarioResults(data) {
    const el = document.getElementById('results-container');
    let html = '';

    html += `<div class="result-header">
        <h3>${data.title}</h3>
        <p>${data.description}</p>
        <div class="result-metric">${(data.total_affected_documents || data.total_affected || data.total_connected || 0).toLocaleString()}</div>
        <div class="result-metric-label">${data.total_affected_documents ? 'Documents Affected' : data.total_affected ? 'Total Affected (Direct + Indirect)' : 'Connected Entities'}</div>
        <div style="margin-top:8px;"><span class="time-badge">${data.query_time_ms}ms query time</span></div>
    </div>`;

    if (data.breakdown_by_type) {
        html += '<div class="result-breakdown"><h4>Breakdown by Type</h4>';
        const bd = data.breakdown_by_type;
        for (const [type, val] of Object.entries(bd)) {
            const count = typeof val === 'object' ? val.count : val;
            const label = TYPE_LABELS[type] || type;
            html += `<div class="breakdown-row"><span>${label}</span><span class="count">${count.toLocaleString()}</span></div>`;
        }
        html += '</div>';
    }

    if (data.direct_documents !== undefined) {
        html += `<div class="result-breakdown"><h4>Impact Radius</h4>`;
        html += `<div class="breakdown-row"><span>Direct (same contract set)</span><span class="count">${data.direct_documents}</span></div>`;
        html += `<div class="breakdown-row"><span>Indirect (via shared entities)</span><span class="count">${data.indirect_documents}</span></div>`;
        html += '</div>';
    }

    if (data.connected_entities) {
        html += '<div class="result-breakdown" style="margin-top:12px;"><h4>Connected Entities Found</h4>';
        data.connected_entities.forEach(e => {
            html += `<div class="entity-item" onclick="loadEntityGraph('${e.name.replace(/'/g, "\\'")}')">
                <span>${e.name}</span>
                <span class="entity-type">${e.type} · ${e.hops} hop${e.hops !== 1 ? 's' : ''}</span>
            </div>`;
        });
        html += '</div>';
    }

    if (data.entities_by_hop) {
        html += '<div class="result-breakdown" style="margin-top:12px;"><h4>Entities by Graph Depth</h4>';
        for (const [hop, count] of Object.entries(data.entities_by_hop)) {
            const details = data.hop_details?.[hop] || [];
            html += `<div class="hop-card">
                <h5>Hop ${hop}: ${count} entities</h5>
                <div class="hop-entities">
                    ${details.map(d => `<span class="hop-entity" onclick="loadEntityGraph('${d.name.replace(/'/g, "\\'")}')">${d.name} (${d.type})</span>`).join('')}
                </div>
            </div>`;
        }
        html += '</div>';
    }

    if (data.unique_vessels_affected) {
        html += `<div class="result-breakdown" style="margin-top:12px;"><h4>Vessels Affected: ${data.unique_vessels_affected}</h4>`;
        (data.sample_vessels || []).forEach(v => {
            html += `<div class="entity-item" onclick="loadEntityGraph('${v.replace(/'/g, "\\'")}')"><span>${v}</span><span class="entity-type">Vessel</span></div>`;
        });
        html += '</div>';
    }

    el.innerHTML = html;
}

// ─── PIPELINE VIEWER ───────────────────────────────────────────────────────────
async function togglePipeline() {
    const code = document.getElementById('pipeline-code');
    if (code.style.display === 'block') { code.style.display = 'none'; return; }
    const data = await api('/api/pipeline');
    code.textContent = JSON.stringify(data, null, 2);
    code.style.display = 'block';
}

// ─── UTIL ──────────────────────────────────────────────────────────────────────
async function api(url, method = 'GET', body = null) {
    const opts = { method, headers: {} };
    if (body) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
    const res = await fetch(API + url, opts);
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
    return res.json();
}

function showLoading(text, sub = '') {
    document.getElementById('loading-text').textContent = text;
    document.getElementById('loading-sub').textContent = sub;
    document.getElementById('loading-overlay').style.display = 'flex';
}
function hideLoading() { document.getElementById('loading-overlay').style.display = 'none'; }

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ─── VECTOR EMBEDDINGS ─────────────────────────────────────────────────────────
async function checkVectorStatus() {
    try {
        const data = await api('/api/vector/status');
        const btn = document.getElementById('btn-embed');
        const badge = document.getElementById('vector-status');
        btn.style.display = '';
        if (data.paragraph_count > 0 && data.index_ready) {
            badge.style.display = '';
            badge.textContent = `Vectors: ${data.paragraph_count.toLocaleString()} paragraphs`;
            badge.className = 'badge badge-connected';
            btn.textContent = 'Re-embed Paragraphs';
        } else if (data.paragraph_count > 0) {
            badge.style.display = '';
            badge.textContent = 'Vector index building...';
            badge.className = 'badge badge-pending';
        } else {
            badge.style.display = 'none';
            btn.textContent = 'Embed Paragraphs (Voyage AI)';
        }
    } catch(e) {}
}

async function embedParagraphs() {
    const btn = document.getElementById('btn-embed');
    btn.disabled = true;
    btn.textContent = 'Embedding... (this takes a few minutes)';
    const badge = document.getElementById('vector-status');
    badge.style.display = '';
    badge.textContent = 'Embedding...';
    badge.className = 'badge badge-pending';
    try {
        const data = await api('/api/vector/embed-paragraphs', 'POST');
        badge.textContent = `Embedded ${data.embedded.toLocaleString()} paragraphs (${(data.elapsed_ms/1000).toFixed(0)}s)`;
        badge.className = 'badge badge-connected';
        btn.textContent = 'Re-embed Paragraphs';
        setTimeout(checkVectorStatus, 30000);
    } catch(e) {
        badge.textContent = 'Embed failed';
        badge.className = 'badge badge-error';
    }
    btn.disabled = false;
}

// ─── ARCHITECTURE MODAL ────────────────────────────────────────────────────────
function toggleArchModal() {
    const modal = document.getElementById('arch-modal');
    modal.style.display = modal.style.display === 'none' ? 'flex' : 'none';
}
document.addEventListener('keydown', e => {
    if (e.key === 'Escape') document.getElementById('arch-modal').style.display = 'none';
});
document.getElementById('arch-modal')?.addEventListener('click', e => {
    if (e.target.id === 'arch-modal') e.target.style.display = 'none';
});

// ─── EVENT LISTENERS ───────────────────────────────────────────────────────────
document.getElementById('btn-architecture').addEventListener('click', toggleArchModal);
document.getElementById('btn-generate').addEventListener('click', generateData);
document.getElementById('btn-back-to-graph').addEventListener('click', backToGraph);
document.getElementById('btn-entity-search').addEventListener('click', searchEntities);
document.getElementById('btn-run-scenario').addEventListener('click', runScenario);
document.getElementById('btn-filter').addEventListener('click', () => loadDocuments(1));
document.getElementById('btn-overview').addEventListener('click', () => { backToGraph(); loadGraphOverview(); });
document.getElementById('btn-fit').addEventListener('click', () => network && network.fit());
document.getElementById('btn-pipeline').addEventListener('click', togglePipeline);

document.getElementById('entity-search').addEventListener('keydown', e => { if (e.key === 'Enter') searchEntities(); });
document.getElementById('filter-type').addEventListener('change', () => loadDocuments(1));

document.querySelectorAll('.scenario-btn').forEach(btn => {
    btn.addEventListener('click', () => { backToGraph(); selectScenario(btn.dataset.scenario); });
});

// ─── INIT ──────────────────────────────────────────────────────────────────────
checkStatus();
setTimeout(checkVectorStatus, 2000);
