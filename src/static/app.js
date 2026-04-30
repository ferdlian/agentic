/**
 * Agentic Dev Team — Frontend Application
 * Handles WebSocket communication, UI state, and real-time updates.
 */

// ═══ State ═══════════════════════════════════════════════════════════
let state = {
    projectId: null,
    ws: null,
    status: 'idle', // idle, running, completed, failed
    currentPhase: null,
    logs: [],
    logCount: 0,
};

// ═══ DOM References ══════════════════════════════════════════════════
const elements = {
    heroSection: document.getElementById('heroSection'),
    dashboardSection: document.getElementById('dashboardSection'),
    appDescription: document.getElementById('appDescription'),
    startBtn: document.getElementById('startBtn'),
    charCount: document.getElementById('charCount'),
    navStatus: document.getElementById('navStatus'),
    logContainer: document.getElementById('logContainer'),
    fileTree: document.getElementById('fileTree'),
    fileCount: document.getElementById('fileCount'),
    pipelineBar: document.getElementById('pipelineBar'),
    codePreviewOverlay: document.getElementById('codePreviewOverlay'),
    codePreviewTitle: document.getElementById('codePreviewTitle'),
    codePreviewContent: document.getElementById('codePreviewContent'),
    completionBanner: document.getElementById('completionBanner'),
    modelSelect: document.getElementById('modelSelect'),
    projectName: document.getElementById('projectName'),
    apiKey: document.getElementById('apiKey'),
    apiKeyLabel: document.getElementById('apiKeyLabel'),
    customApiBase: document.getElementById('customApiBase'),
    customHostRow: document.getElementById('customHostRow'),
    verifyBtn: document.getElementById('verifyBtn'),
    verifyStatus: document.getElementById('verifyStatus'),
    promptSection: document.getElementById('promptSection'),
    configSection: document.getElementById('configSection'),
};

// ═══ Character Counter ═══════════════════════════════════════════════
elements.appDescription.addEventListener('input', () => {
    elements.charCount.textContent = elements.appDescription.value.length;
});

// ═══ Dynamic Models ═════════════════════════════════════════════════════
async function loadModels() {
    try {
        const response = await fetch('/api/models');
        const data = await response.json();

        if (data.groups && data.groups.length > 0) {
            elements.modelSelect.innerHTML = ''; // Clear placeholder

            data.groups.forEach(group => {
                const optgroup = document.createElement('optgroup');
                optgroup.label = group.label;

                group.models.forEach(model => {
                    const option = document.createElement('option');
                    option.value = model.value;
                    option.textContent = model.name;
                    
                    if (model.api_base) {
                        option.dataset.apiBase = model.api_base;
                    }
                    if (model.is_default) {
                        option.selected = true;
                    }

                    optgroup.appendChild(option);
                });

                elements.modelSelect.appendChild(optgroup);
            });
            
            // Trigger change handler to setup UI based on default selection
            onModelChange();
        } else {
            elements.modelSelect.innerHTML = '<option disabled>Failed to load models</option>';
        }
    } catch (error) {
        console.error('Error loading models:', error);
        elements.modelSelect.innerHTML = '<option disabled>Error loading models</option>';
    }
}

// ═══ Model Change Handler ═════════════════════════════════════════════
function onModelChange() {
    const selectedOption = elements.modelSelect.selectedOptions[0];
    const apiBase = selectedOption?.dataset?.apiBase || '';
    const isCustom = Boolean(apiBase);

    // Show/hide custom host row
    elements.customHostRow.style.display = isCustom ? '' : 'none';

    // Auto-fill the custom host URL from data attribute
    if (isCustom && elements.customApiBase.value === '') {
        elements.customApiBase.value = apiBase;
    } else if (!isCustom) {
        elements.customApiBase.value = '';
    }

    // Update API key label
    if (elements.apiKeyLabel) {
        elements.apiKeyLabel.textContent = isCustom
            ? 'API Key (optional for custom host)'
            : 'Gemini API Key';
    }

    // Update API key placeholder
    elements.apiKey.placeholder = isCustom
        ? 'Leave empty if not required'
        : 'Enter your API Key (optional if set in .env)';
}

// ═══ Configuration Verification ══════════════════════════════════════
async function verifyConfig() {
    const model = elements.modelSelect.value;
    const api_key = elements.apiKey.value.trim() || null;
    const api_base = elements.customApiBase.value.trim() || null;

    elements.verifyBtn.disabled = true;
    elements.verifyBtn.innerHTML = '<span class="spinner"></span> Verifying...';
    
    try {
        const response = await fetch('/api/verify-config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ model, api_key, api_base }),
        });

        const data = await response.json();
        
        if (response.ok) {
            // Success
            elements.verifyBtn.classList.add('hidden');
            elements.verifyStatus.classList.remove('hidden');
            
            // Unlock step 2
            elements.promptSection.classList.remove('locked');
            elements.appDescription.disabled = false;
            elements.appDescription.placeholder = "Enter your application description here...";
            elements.startBtn.disabled = false;
            elements.startBtn.title = "";
            
            addLog('success', `✅ Configuration verified: ${data.model} connected.`);
        } else {
            throw new Error(data.detail || data.message);
        }
    } catch (error) {
        console.error('Verification failed:', error);
        addLog('error', `❌ Verification failed: ${error.message}`);
        showErrorModal('Verification Failed', error.message);
        
        elements.verifyBtn.disabled = false;
        elements.verifyBtn.innerHTML = `
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
            </svg>
            Verify & Connect
        `;
    }
}

// ═══ Start Project ═══════════════════════════════════════════════════
async function startProject() {
    const description = elements.appDescription.value.trim();

    if (!description) {
        shakeElement(elements.appDescription);
        return;
    }

    if (description.length < 20) {
        addLog('system', '⚠️ Please provide a more detailed description (min 20 characters)');
        shakeElement(elements.appDescription);
        return;
    }

    const model = elements.modelSelect.value;
    const project_name = elements.projectName.value.trim() || null;
    const api_key = elements.apiKey.value.trim() || null;
    const api_base = elements.customApiBase.value.trim() || null;

    // Disable button
    elements.startBtn.disabled = true;
    elements.startBtn.innerHTML = '<span class="spinner"></span> Starting...';

    try {
        const response = await fetch('/api/projects', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ 
                description,
                project_name,
                model,
                api_key,
                api_base
            }),
        });

        const data = await response.json();
        state.projectId = data.project_id;

        // Switch to dashboard view
        switchToDashboard();

        // Connect WebSocket
        connectWebSocket(data.project_id);

        // Update status
        updateNavStatus('running', 'Pipeline Running');

    } catch (error) {
        console.error('Failed to start project:', error);
        addLog('error', `❌ Failed to start: ${error.message}`);
        elements.startBtn.disabled = false;
        elements.startBtn.innerHTML = `
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polygon points="5 3 19 12 5 21 5 3"/>
            </svg>
            Start Building
        `;
    }
}

// ═══ WebSocket ═══════════════════════════════════════════════════════
function connectWebSocket(projectId) {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/${projectId}`;

    state.ws = new WebSocket(wsUrl);

    state.ws.onopen = () => {
        addLog('success', '🔌 Connected to pipeline — watching agent activity...');
    };

    state.ws.onmessage = (event) => {
        try {
            const message = JSON.parse(event.data);
            handleMessage(message);
        } catch (e) {
            console.error('Failed to parse WebSocket message:', e);
        }
    };

    state.ws.onclose = () => {
        if (state.status === 'running') {
            addLog('system', '🔌 WebSocket disconnected. Reconnecting...');
            setTimeout(() => {
                connectWebSocket(projectId);
            }, 3000);
        }
    };

    state.ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        addLog('error', '❌ WebSocket connection error');
    };
}

// ═══ Message Handler ═════════════════════════════════════════════════
function handleMessage(message) {
    const { type, data } = message;

    switch (type) {
        case 'state_sync':
            if (data.logs) {
                data.logs.forEach(log => {
                    const logType = log.data?.log_type || log.type || 'system';
                    const logMsg = log.data?.message || JSON.stringify(log.data);
                    addLog(logType, logMsg);
                });
            }
            if (data.current_phase) {
                setActivePhase(data.current_phase);
            }
            if (data.status === 'completed') {
                state.status = 'completed';
                updateNavStatus('completed', 'Completed');
                elements.completionBanner.classList.remove('hidden');
            }
            break;

        case 'pipeline_start':
            addLog('success', data.message || '🚀 Pipeline started');
            state.status = 'running';
            break;

        case 'agents_ready':
            addLog('success', data.message || '🤖 Agents ready');
            break;

        case 'crew_start':
            addLog('system', data.message || '⚡ Crew executing');
            break;

        case 'phase_start':
            addLog('agent', `📌 ${data.message || 'Phase started: ' + data.phase}`);
            setActivePhase(data.phase);
            break;

        case 'phase_complete':
            addLog('success', `✅ ${data.message || 'Phase complete: ' + data.phase}`);
            setPhaseComplete(data.phase);
            // Refresh files when a phase completes
            refreshFiles();
            break;

        case 'agent_action':
            addLog('agent', data.message || 'Agent action');
            break;

        case 'agent_log':
            // Main log stream from CrewAI step_callback and notifications
            addLog(data.log_type || 'system', data.message || '');
            // Auto-refresh files when tool is used (might have written files)
            if (data.log_type === 'tool' && data.message?.includes('Tool result')) {
                refreshFiles();
            }
            break;

        case 'token_usage':
            updateTokenMetrics(data);
            break;

        case 'token_error':
            showErrorModal(data.message, data.detail);
            break;

        case 'tool_use':
            addLog('tool', `🔧 Tool: ${data.tool || ''} — ${data.message || ''}`);
            break;

        case 'file_written':
            addLog('success', `📄 File written: ${data.path || ''}`);
            refreshFiles();
            break;

        case 'pipeline_complete':
            addLog('success', data.message || '🎉 Pipeline complete!');
            state.status = 'completed';
            updateNavStatus('completed', 'Completed');
            elements.completionBanner.classList.remove('hidden');
            setPhaseComplete('analysis');
            setPhaseComplete('development');
            setPhaseComplete('qa');
            refreshFiles();
            break;

        case 'pipeline_error':
            addLog('error', data.message || '❌ Pipeline error');
            state.status = 'failed';
            updateNavStatus('error', 'Failed');
            break;

        default:
            if (data?.message) {
                addLog(data.log_type || 'system', data.message);
            }
    }
}

// ═══ UI Helpers ══════════════════════════════════════════════════════
function switchToDashboard() {
    elements.heroSection.classList.add('hidden');
    elements.dashboardSection.classList.remove('hidden');
}

function updateNavStatus(status, text) {
    const dot = elements.navStatus.querySelector('.status-dot');
    const label = elements.navStatus.querySelector('.status-text');

    dot.className = 'status-dot';
    label.textContent = text;

    if (status === 'running') {
        dot.classList.add('running');
    } else if (status === 'completed') {
        dot.style.background = '#10b981';
        dot.style.animation = 'none';
    } else if (status === 'error') {
        dot.style.background = '#ef4444';
        dot.style.animation = 'none';
    }
}

function setActivePhase(phase) {
    state.currentPhase = phase;
    const phases = ['analysis', 'development', 'qa'];
    const connectors = elements.pipelineBar.querySelectorAll('.pipeline-connector');

    phases.forEach((p, i) => {
        const step = document.getElementById(`step-${p}`);
        if (!step) return;

        // Don't override completed phases
        if (step.classList.contains('completed')) return;

        step.classList.remove('active');

        if (p === phase) {
            step.classList.add('active');
            step.querySelector('.step-status').textContent = 'Running';
            // Activate connector before this step
            if (i > 0 && connectors[i - 1]) {
                connectors[i - 1].classList.add('active');
            }
        }
    });
}

function setPhaseComplete(phase) {
    const step = document.getElementById(`step-${phase}`);
    if (!step) return;

    step.classList.remove('active');
    step.classList.add('completed');
    step.querySelector('.step-status').textContent = 'Complete';

    const phases = ['analysis', 'development', 'qa'];
    const idx = phases.indexOf(phase);
    const connectors = elements.pipelineBar.querySelectorAll('.pipeline-connector');

    if (idx >= 0 && idx < connectors.length) {
        connectors[idx].classList.remove('active');
        connectors[idx].classList.add('completed');
    }
}

// ═══ Logging ═════════════════════════════════════════════════════════
function addLog(type, text) {
    if (!text || text.trim() === '') return;
    
    state.logCount++;
    const now = new Date();
    const time = now.toLocaleTimeString('en-US', { hour12: false });

    // Determine CSS class and optional prefix icon
    let cssClass = type;
    if (!['agent', 'tool', 'success', 'error', 'system'].includes(type)) {
        cssClass = 'system';
    }

    const entry = document.createElement('div');
    entry.className = `log-entry log-${cssClass}`;
    
    // Format the text — handle separator lines
    const isSeparator = text.includes('━━━');
    
    if (isSeparator) {
        entry.innerHTML = `
            <span class="log-time">${time}</span>
            <span class="log-text log-separator">${escapeHtml(text)}</span>
        `;
    } else {
        entry.innerHTML = `
            <span class="log-time">${time}</span>
            <span class="log-badge">${getLogBadge(cssClass)}</span>
            <span class="log-text">${escapeHtml(text)}</span>
        `;
    }

    elements.logContainer.appendChild(entry);
    
    // Auto-scroll to bottom
    elements.logContainer.scrollTop = elements.logContainer.scrollHeight;

    state.logs.push({ type, text, time });

    // Keep max 500 log entries in DOM for performance
    while (elements.logContainer.children.length > 500) {
        elements.logContainer.removeChild(elements.logContainer.firstChild);
    }
}

function getLogBadge(type) {
    const badges = {
        agent: 'AGENT',
        tool: 'TOOL',
        success: '  OK ',
        error: ' ERR ',
        system: ' SYS ',
    };
    return badges[type] || ' LOG ';
}

function clearLogs() {
    elements.logContainer.innerHTML = '';
    state.logs = [];
    state.logCount = 0;
    addLog('system', '🗑️ Logs cleared');
}

// ═══ File Explorer ═══════════════════════════════════════════════════
async function refreshFiles() {
    if (!state.projectId) return;

    try {
        const response = await fetch(`/api/projects/${state.projectId}/files`);
        const data = await response.json();

        if (data.files && data.files.length > 0) {
            renderFileTree(data.files);
            elements.fileCount.textContent = `${data.files.length} files`;
        }
    } catch (e) {
        console.error('Failed to refresh files:', e);
    }
}

function renderFileTree(files) {
    elements.fileTree.innerHTML = '';

    files.sort((a, b) => a.path.localeCompare(b.path));

    files.forEach(file => {
        const item = document.createElement('div');
        item.className = 'file-item';
        item.onclick = () => openFile(file.path);

        const icon = getFileIcon(file.path);
        const size = formatFileSize(file.size);

        item.innerHTML = `
            <span class="file-icon">${icon}</span>
            <span class="file-name" title="${escapeHtml(file.path)}">${escapeHtml(file.path)}</span>
            <span class="file-size">${size}</span>
        `;

        elements.fileTree.appendChild(item);
    });
}

function getFileIcon(path) {
    const ext = path.split('.').pop().toLowerCase();
    const icons = {
        js: '🟨', jsx: '⚛️', ts: '🔷', tsx: '⚛️',
        py: '🐍', html: '🌐', css: '🎨', scss: '🎨',
        json: '📋', md: '📝', yml: '⚙️', yaml: '⚙️',
        env: '🔒', sql: '🗄️', sh: '⚡', txt: '📄',
        svg: '🖼️', png: '🖼️', jpg: '🖼️',
    };
    return icons[ext] || '📄';
}

async function openFile(filePath) {
    if (!state.projectId) return;

    try {
        const response = await fetch(`/api/projects/${state.projectId}/files/${filePath}`);
        const data = await response.json();

        elements.codePreviewTitle.textContent = filePath;
        elements.codePreviewContent.textContent = data.content;

        const ext = filePath.split('.').pop().toLowerCase();
        const langMap = {
            js: 'javascript', jsx: 'javascript', ts: 'typescript', tsx: 'typescript',
            py: 'python', html: 'xml', css: 'css', json: 'json',
            md: 'markdown', yml: 'yaml', yaml: 'yaml', sql: 'sql', sh: 'bash',
        };
        const lang = langMap[ext];
        if (lang) {
            elements.codePreviewContent.className = `language-${lang}`;
        }
        hljs.highlightElement(elements.codePreviewContent);

        elements.codePreviewOverlay.classList.remove('hidden');

    } catch (e) {
        console.error('Failed to open file:', e);
        addLog('error', `Failed to open file: ${filePath}`);
    }
}

function closeCodePreview(event) {
    if (event && event.target !== elements.codePreviewOverlay) return;
    elements.codePreviewOverlay.classList.add('hidden');
}

// Close on Escape
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        elements.codePreviewOverlay.classList.add('hidden');
    }
});

// ═══ Utilities ═══════════════════════════════════════════════════════
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatFileSize(bytes) {
    if (!bytes || bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

function shakeElement(el) {
    el.style.animation = 'none';
    el.offsetHeight;
    el.style.animation = 'shake 0.5s ease';
    setTimeout(() => { el.style.animation = ''; }, 500);
}

// Add shake keyframes
const shakeStyle = document.createElement('style');
shakeStyle.textContent = `
    @keyframes shake {
        0%, 100% { transform: translateX(0); }
        20% { transform: translateX(-8px); }
        40% { transform: translateX(8px); }
        60% { transform: translateX(-4px); }
        80% { transform: translateX(4px); }
    }
`;
document.head.appendChild(shakeStyle);

// ═══ Auto-refresh files every 5 seconds ═══
setInterval(() => {
    if (state.status === 'running' && state.projectId) {
        refreshFiles();
    }
}, 5000);

function togglePassword() {
    const input = document.getElementById('apiKey');
    input.type = input.type === 'password' ? 'text' : 'password';
}

// ═══ Ctrl+Enter to submit ═══
elements.appDescription.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
        startProject();
    }
});

// ═══ Metrics & Modals ═══════════════════════════════════════════════
function updateTokenMetrics(data) {
    const { prompt_tokens, completion_tokens, total_tokens } = data;
    
    if (prompt_tokens !== undefined) {
        document.getElementById('promptTokens').textContent = prompt_tokens.toLocaleString();
    }
    if (completion_tokens !== undefined) {
        document.getElementById('completionTokens').textContent = completion_tokens.toLocaleString();
    }
    if (total_tokens !== undefined) {
        document.getElementById('totalTokens').textContent = total_tokens.toLocaleString();
    }
}

function showErrorModal(title, detail) {
    const modal = document.getElementById('errorModal');
    const card = modal.querySelector('.modal-card');
    const titleEl = modal.querySelector('.modal-title');
    const messageEl = document.getElementById('errorMessage');
    const detailsEl = document.getElementById('errorDetails');
    const iconEl = modal.querySelector('.modal-icon');
    
    const isQuota = detail && (detail.toLowerCase().includes('quota') || detail.toLowerCase().includes('exhausted'));
    
    if (isQuota) {
        titleEl.textContent = 'API Quota Exceeded';
        messageEl.textContent = 'Sistem mendeteksi bahwa kuota API Gemini Anda telah habis atau Anda terkena limitasi rate. Silakan tunggu beberapa saat atau ganti API Key Anda di bagian konfigurasi.';
        iconEl.textContent = '🏮'; // Or a distinctive "flag" icon
        card.style.borderColor = '#ef4444';
    } else {
        titleEl.textContent = title || 'Verification Failed';
        messageEl.textContent = 'Terjadi kesalahan saat memverifikasi konfigurasi Anda. Silakan periksa detail di bawah ini.';
        iconEl.textContent = '🚫';
        card.style.borderColor = '';
    }
    
    detailsEl.textContent = detail || '';
    modal.classList.remove('hidden');
}

function closeErrorModal() {
    document.getElementById('errorModal').classList.add('hidden');
}

console.log('%c🤖 Agentic Dev Team Dashboard', 'font-size: 16px; font-weight: bold; color: #a78bfa;');
console.log('%cReady to build your next project.', 'color: #8b8b9e;');

// Initialize
loadModels();
