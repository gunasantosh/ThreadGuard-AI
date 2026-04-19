const API_BASE = 'http://127.0.0.1:8002/api';
let currentLevel = 'L1';
let pollInterval;

// Elements
const navItems = document.querySelectorAll('.nav-item');
const viewTitle = document.getElementById('current-view-title');
const dashboardContent = document.getElementById('dashboard-content');

// Formatting utilities
const formatDate = (dateString) => {
    try {
        const d = new Date(dateString + "Z");
        return d.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit', second:'2-digit'});
    } catch {
        return dateString;
    }
};

// Event Listeners
navItems.forEach(item => {
    item.addEventListener('click', (e) => {
        navItems.forEach(nav => nav.classList.remove('active'));
        e.target.classList.add('active');
        currentLevel = e.target.getAttribute('data-level');
        viewTitle.innerText = e.target.innerText;
        fetchData();
    });
});

async function fetchData() {
    try {
        if (currentLevel === 'ALL') {
            const res = await fetch(`${API_BASE}/audit`);
            const data = await res.json();
            renderAuditLog(data);
        } else if (currentLevel === 'SETTINGS') {
            const res = await fetch(`${API_BASE}/settings`);
            const data = await res.json();
            renderSettings(data);
        } else {
            const res = await fetch(`${API_BASE}/incidents?level=${currentLevel}`);
            const data = await res.json();
            renderIncidents(data);
        }
    } catch (err) {
        console.error('Failed to fetch data', err);
    }
}

function renderIncidents(incidents) {
    if (incidents.length === 0) {
        dashboardContent.innerHTML = `
            <div class="empty-state">
                <svg width="48" height="48" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"></path></svg>
                <h3>No pending incidents</h3>
                <p>All clear at ${currentLevel} level.</p>
            </div>
        `;
        return;
    }
    
    dashboardContent.innerHTML = incidents.map(inc => `
        <div class="incident-card" id="card-${inc.incident_id}">
            <div class="card-header">
                <span class="module-badge">${inc.module}</span>
                <span class="severity-badge severity-${inc.severity}">${inc.severity} Severity</span>
            </div>
            <div class="card-body">
                <div class="issue-type">${inc.issue_type}</div>
                <div class="log-snippet">${inc.log_message || 'No specific log found'}</div>
                <div class="timestamp">Detected: ${formatDate(inc.detected_time)}</div>
            </div>
            <div class="card-actions">
                <button class="btn btn-approve" onclick="handleAction('${inc.incident_id}', 'approve')">Approve Restart</button>
                <button class="btn btn-reject" onclick="handleAction('${inc.incident_id}', 'reject')">Reject</button>
            </div>
        </div>
    `).join('');
}

function renderAuditLog(logs) {
    if (logs.length === 0) {
        dashboardContent.innerHTML = `<div class="empty-state">No audit logs found.</div>`;
        return;
    }
    
    dashboardContent.innerHTML = `
        <table class="audit-table">
            <thead>
                <tr>
                    <th>Time</th>
                    <th>Module</th>
                    <th>Severity</th>
                    <th>Level</th>
                    <th>Status</th>
                    <th>Restart Log</th>
                </tr>
            </thead>
            <tbody>
                ${logs.map(log => `
                    <tr>
                        <td>${formatDate(log.detected_time)}</td>
                        <td>${log.module}</td>
                        <td><span class="severity-badge severity-${log.severity}">${log.severity}</span></td>
                        <td>${log.assigned_level}</td>
                        <td>${log.status}</td>
                        <td>${log.restart_status || '-'}</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

function renderSettings(settings) {
    const esc_l1_low = settings.esc_l1_low || '90';
    const esc_l1_medium = settings.esc_l1_medium || '60';
    const esc_l1_high = settings.esc_l1_high || '30';
    
    const esc_l2_low = settings.esc_l2_low || '90';
    const esc_l2_medium = settings.esc_l2_medium || '60';
    const esc_l2_high = settings.esc_l2_high || '30';

    dashboardContent.innerHTML = `
        <div class="settings-panel">
            <h3>SLA Escalation Settings</h3>
            <p style="margin-bottom:20px; color:var(--text-secondary);">Configure the timeout (in seconds) before an incident automatically escalates to the next level.</p>
            
            <div style="display:flex; gap:20px;">
                <div style="flex:1">
                    <h4>L1 to L2 Escalation</h4>
                    <br/>
                    <div class="form-group"><label>Low Severity</label><input type="number" id="esc_l1_low" value="${esc_l1_low}" /></div>
                    <div class="form-group"><label>Medium Severity</label><input type="number" id="esc_l1_medium" value="${esc_l1_medium}" /></div>
                    <div class="form-group"><label>High Severity</label><input type="number" id="esc_l1_high" value="${esc_l1_high}" /></div>
                </div>
                <div style="flex:1">
                    <h4>L2 to L3 Escalation</h4>
                    <br/>
                    <div class="form-group"><label>Low Severity</label><input type="number" id="esc_l2_low" value="${esc_l2_low}" /></div>
                    <div class="form-group"><label>Medium Severity</label><input type="number" id="esc_l2_medium" value="${esc_l2_medium}" /></div>
                    <div class="form-group"><label>High Severity</label><input type="number" id="esc_l2_high" value="${esc_l2_high}" /></div>
                </div>
            </div>

            <button class="btn btn-approve" style="max-width: 200px; margin-top:20px;" onclick="saveSettings()">Save Configuration</button>
        </div>
    `;
}

async function saveSettings() {
    const payload = {
        esc_l1_low: document.getElementById('esc_l1_low').value,
        esc_l1_medium: document.getElementById('esc_l1_medium').value,
        esc_l1_high: document.getElementById('esc_l1_high').value,
        esc_l2_low: document.getElementById('esc_l2_low').value,
        esc_l2_medium: document.getElementById('esc_l2_medium').value,
        esc_l2_high: document.getElementById('esc_l2_high').value
    };

    try {
        const res = await fetch(`${API_BASE}/settings`, { 
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (res.ok) alert('Settings saved successfully!');
        else alert('Failed to save settings');
    } catch(err) {
        console.error(err);
        alert('Error saving settings');
    }
}

async function handleAction(id, action) {
    const card = document.getElementById(`card-${id}`);
    if (card) card.style.opacity = '0.5';
    
    try {
        const res = await fetch(`${API_BASE}/incidents/${id}/${action}`, { method: 'POST' });
        if (res.ok) fetchData();
        else alert('Failed to process action');
    } catch (err) {
        console.error(err);
        if (card) card.style.opacity = '1';
    }
}

// Start polling
fetchData();
pollInterval = setInterval(() => {
    // Only poll metrics if not in settings or audit tab to prevent input wipe
    if (currentLevel !== 'SETTINGS' && currentLevel !== 'ALL') {
        fetchData();
    }
}, 3000);
