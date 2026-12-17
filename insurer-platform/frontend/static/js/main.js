/**
 * ProGen Health Adherence Platform
 * Main JavaScript File
 */

// API Base URL
const API_BASE = 'http://localhost:8000';

// Store JWT token
let authToken = localStorage.getItem('authToken');

// ===== Utility Functions =====

function showAlert(message, type = 'success') {
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type}`;
    alertDiv.innerHTML = `
        <span>${message}</span>
        <button onclick="this.parentElement.remove()" style="background: none; border: none; color: inherit; cursor: pointer; margin-left: auto;">×</button>
    `;
    alertDiv.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        z-index: 10000;
        padding: 1rem 1.5rem;
        border-radius: 8px;
        display: flex;
        align-items: center;
        gap: 1rem;
        max-width: 400px;
        animation: slideIn 0.3s ease;
    `;
    
    if (type === 'success') {
        alertDiv.style.background = 'rgba(48, 209, 88, 0.15)';
        alertDiv.style.border = '1px solid var(--teal)';
        alertDiv.style.color = 'var(--teal)';
    } else if (type === 'error') {
        alertDiv.style.background = 'rgba(255, 69, 58, 0.15)';
        alertDiv.style.border = '1px solid var(--red)';
        alertDiv.style.color = 'var(--red)';
    }
    
    document.body.appendChild(alertDiv);
    
    setTimeout(() => {
        alertDiv.style.animation = 'fadeOut 0.3s ease';
        setTimeout(() => alertDiv.remove(), 300);
    }, 5000);
}

function formatDate(dateString) {
    if (!dateString) return 'N/A';
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', { 
        year: 'numeric', 
        month: 'short', 
        day: 'numeric' 
    });
}

function formatNumber(num) {
    if (num === null || num === undefined) return 'N/A';
    return new Intl.NumberFormat().format(num);
}

function formatPercent(num) {
    if (num === null || num === undefined) return 'N/A';
    return `${(num * 100).toFixed(1)}%`;
}

function formatCurrency(num) {
    if (num === null || num === undefined) return 'N/A';
    return new Intl.NumberFormat('en-US', { 
        style: 'currency', 
        currency: 'USD' 
    }).format(num);
}

// ===== API Helper Functions =====

async function apiRequest(endpoint, options = {}) {
    const headers = {
        'Content-Type': 'application/json',
        ...options.headers
    };
    
    if (authToken) {
        headers['Authorization'] = `Bearer ${authToken}`;
    }
    
    const response = await fetch(`${API_BASE}${endpoint}`, {
        ...options,
        headers
    });
    
    if (response.status === 401) {
        // Token expired, redirect to login
        localStorage.removeItem('authToken');
        window.location.href = '/login';
        return;
    }
    
    return response;
}

// ===== Authentication =====

async function handleLogin(event) {
    event.preventDefault();
    
    const form = event.target;
    const email = form.email.value;
    const password = form.password.value;
    
    const submitBtn = form.querySelector('button[type="submit"]');
    const originalText = submitBtn.textContent;
    submitBtn.textContent = 'Signing in...';
    submitBtn.disabled = true;
    
    try {
        const response = await fetch(`${API_BASE}/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: new URLSearchParams({ username: email, password: password })
        });
        
        if (response.ok) {
            const data = await response.json();
            localStorage.setItem('authToken', data.access_token);
            authToken = data.access_token;
            window.location.href = '/dashboard';
        } else {
            const error = await response.json();
            showAlert(error.detail || 'Invalid credentials', 'error');
        }
    } catch (err) {
        showAlert('Connection error. Please try again.', 'error');
    } finally {
        submitBtn.textContent = originalText;
        submitBtn.disabled = false;
    }
}

async function handleRegister(event) {
    event.preventDefault();
    
    const form = event.target;
    const data = {
        email: form.email.value,
        password: form.password.value,
        full_name: form.full_name.value,
        company_name: form.company_name.value,
        npi: form.npi?.value || null
    };
    
    if (form.password.value !== form.confirm_password.value) {
        showAlert('Passwords do not match', 'error');
        return;
    }
    
    const submitBtn = form.querySelector('button[type="submit"]');
    const originalText = submitBtn.textContent;
    submitBtn.textContent = 'Creating account...';
    submitBtn.disabled = true;
    
    try {
        const response = await fetch(`${API_BASE}/auth/register`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        
        if (response.ok) {
            showAlert('Account created successfully! Please login.', 'success');
            setTimeout(() => window.location.href = '/login', 1500);
        } else {
            const error = await response.json();
            showAlert(error.detail || 'Registration failed', 'error');
        }
    } catch (err) {
        showAlert('Connection error. Please try again.', 'error');
    } finally {
        submitBtn.textContent = originalText;
        submitBtn.disabled = false;
    }
}

// ===== Quick Search =====

async function handleQuickSearch(event) {
    event.preventDefault();
    
    const form = event.target;
    const zipCode = form.zip_code.value;
    const resultsDiv = document.getElementById('search-results');
    
    if (!/^\d{5}$/.test(zipCode)) {
        showAlert('Please enter a valid 5-digit ZIP code', 'error');
        return;
    }
    
    resultsDiv.innerHTML = `
        <div style="text-align: center; padding: 2rem;">
            <div class="loading-spinner"></div>
            <p style="margin-top: 1rem; color: var(--text-secondary);">Fetching enrichment data...</p>
        </div>
    `;
    
    try {
        const response = await apiRequest(`/patients/enrich`, {
            method: 'POST',
            body: JSON.stringify({ zip_code: zipCode })
        });
        
        if (response.ok) {
            const data = await response.json();
            displayEnrichmentResults(data, zipCode);
        } else {
            const error = await response.json();
            resultsDiv.innerHTML = `
                <div class="alert alert-error">
                    ${error.detail || 'Failed to fetch enrichment data'}
                </div>
            `;
        }
    } catch (err) {
        resultsDiv.innerHTML = `
            <div class="alert alert-error">
                Connection error. Please try again.
            </div>
        `;
    }
}

function displayEnrichmentResults(data, zipCode) {
    const resultsDiv = document.getElementById('search-results');
    
    const riskLevel = data.risk_score >= 70 ? 'high' : data.risk_score >= 40 ? 'medium' : 'low';
    const riskClass = riskLevel === 'high' ? 'risk-badge-high' : riskLevel === 'medium' ? 'risk-badge-medium' : 'risk-badge-low';
    
    resultsDiv.innerHTML = `
        <div class="card" style="margin-top: 1.5rem;">
            <div class="card-header">
                <h3 class="card-title">Results for ZIP Code: ${zipCode}</h3>
                <span class="risk-badge ${riskClass}">${riskLevel.toUpperCase()} RISK</span>
            </div>
            
            <div class="grid-3" style="gap: 1rem; margin-top: 1rem;">
                <div class="stat-card">
                    <div class="stat-label">Risk Score</div>
                    <div class="stat-value">${data.risk_score}/100</div>
                </div>
                <div class="stat-card">
                    <div class="stat-label">Poverty Rate</div>
                    <div class="stat-value">${formatPercent(data.poverty_rate)}</div>
                </div>
                <div class="stat-card">
                    <div class="stat-label">Uninsured Rate</div>
                    <div class="stat-value">${formatPercent(data.uninsured_rate)}</div>
                </div>
            </div>
            
            <div style="margin-top: 1.5rem;">
                <h4 style="font-size: 0.875rem; color: var(--text-secondary); margin-bottom: 0.75rem;">SDOH Factors</h4>
                <div class="grid-2" style="gap: 0.75rem;">
                    <div class="sdoh-item">
                        <span>Median Income</span>
                        <span style="color: var(--text-primary);">${formatCurrency(data.median_income)}</span>
                    </div>
                    <div class="sdoh-item">
                        <span>Population</span>
                        <span style="color: var(--text-primary);">${formatNumber(data.population)}</span>
                    </div>
                    <div class="sdoh-item">
                        <span>Health Coverage</span>
                        <span style="color: var(--text-primary);">${formatPercent(data.health_coverage_rate)}</span>
                    </div>
                    <div class="sdoh-item">
                        <span>Employment Rate</span>
                        <span style="color: var(--text-primary);">${formatPercent(data.employment_rate)}</span>
                    </div>
                </div>
            </div>
            
            ${data.interventions && data.interventions.length > 0 ? `
                <div style="margin-top: 1.5rem;">
                    <h4 style="font-size: 0.875rem; color: var(--text-secondary); margin-bottom: 0.75rem;">Recommended Interventions</h4>
                    <ul style="list-style: none; padding: 0; display: flex; flex-direction: column; gap: 0.5rem;">
                        ${data.interventions.map(int => `
                            <li style="padding: 0.75rem; background: var(--bg-elevated); border-radius: 8px; display: flex; align-items: center; gap: 0.5rem;">
                                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--teal)" stroke-width="2">
                                    <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
                                    <polyline points="22 4 12 14.01 9 11.01"/>
                                </svg>
                                ${int}
                            </li>
                        `).join('')}
                    </ul>
                </div>
            ` : ''}
        </div>
    `;
}

// ===== Batch Upload =====

function initBatchUpload() {
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    
    if (!dropZone || !fileInput) return;
    
    // Click to upload
    dropZone.addEventListener('click', () => fileInput.click());
    
    // Drag and drop
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });
    
    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('dragover');
    });
    
    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            handleFileUpload(files[0]);
        }
    });
    
    // File input change
    fileInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleFileUpload(e.target.files[0]);
        }
    });
}

async function handleFileUpload(file) {
    if (!file.name.endsWith('.csv')) {
        showAlert('Please upload a CSV file', 'error');
        return;
    }
    
    const progressDiv = document.getElementById('upload-progress');
    const resultsDiv = document.getElementById('upload-results');
    
    progressDiv.style.display = 'block';
    progressDiv.innerHTML = `
        <div style="display: flex; align-items: center; gap: 1rem;">
            <div class="loading-spinner"></div>
            <div>
                <p style="font-weight: 500;">${file.name}</p>
                <p style="font-size: 0.875rem; color: var(--text-secondary);">Uploading and processing...</p>
            </div>
        </div>
        <div class="progress-bar" style="margin-top: 1rem;">
            <div class="progress-fill" style="width: 0%;"></div>
        </div>
    `;
    
    const formData = new FormData();
    formData.append('file', file);
    
    try {
        const response = await fetch(`${API_BASE}/batch/upload`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${authToken}`
            },
            body: formData
        });
        
        if (response.ok) {
            const data = await response.json();
            progressDiv.innerHTML = `
                <div class="alert alert-success">
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
                        <polyline points="22 4 12 14.01 9 11.01"/>
                    </svg>
                    <div>
                        <p style="font-weight: 500;">Upload Complete!</p>
                        <p style="font-size: 0.875rem;">Processed ${data.processed_count || 0} patients</p>
                    </div>
                </div>
            `;
            
            // Reload page to show updated batch history
            setTimeout(() => location.reload(), 2000);
        } else {
            const error = await response.json();
            progressDiv.innerHTML = `
                <div class="alert alert-error">
                    Upload failed: ${error.detail || 'Unknown error'}
                </div>
            `;
        }
    } catch (err) {
        progressDiv.innerHTML = `
            <div class="alert alert-error">
                Connection error. Please try again.
            </div>
        `;
    }
}

// ===== Patient Management =====

async function handlePatientForm(event) {
    event.preventDefault();
    
    const form = event.target;
    const formData = new FormData(form);
    const data = Object.fromEntries(formData.entries());
    
    // Parse arrays
    if (data.conditions) {
        data.conditions = data.conditions.split(',').map(c => c.trim()).filter(c => c);
    }
    if (data.medications) {
        data.medications = data.medications.split(',').map(m => m.trim()).filter(m => m);
    }
    
    const submitBtn = form.querySelector('button[type="submit"]');
    const originalText = submitBtn.textContent;
    submitBtn.textContent = 'Saving...';
    submitBtn.disabled = true;
    
    try {
        const isEdit = form.dataset.patientId;
        const endpoint = isEdit ? `/patients/${form.dataset.patientId}` : '/patients/';
        const method = isEdit ? 'PUT' : 'POST';
        
        const response = await apiRequest(endpoint, {
            method: method,
            body: JSON.stringify(data)
        });
        
        if (response.ok) {
            const patient = await response.json();
            showAlert('Patient saved successfully!', 'success');
            setTimeout(() => window.location.href = `/patients/${patient.id}`, 1000);
        } else {
            const error = await response.json();
            showAlert(error.detail || 'Failed to save patient', 'error');
        }
    } catch (err) {
        showAlert('Connection error. Please try again.', 'error');
    } finally {
        submitBtn.textContent = originalText;
        submitBtn.disabled = false;
    }
}

async function enrichPatient(patientId) {
    const btn = event.target;
    const originalText = btn.textContent;
    btn.textContent = 'Enriching...';
    btn.disabled = true;
    
    try {
        const response = await apiRequest(`/patients/${patientId}/enrich`, {
            method: 'POST'
        });
        
        if (response.ok) {
            showAlert('Patient enriched successfully!', 'success');
            setTimeout(() => location.reload(), 1000);
        } else {
            const error = await response.json();
            showAlert(error.detail || 'Failed to enrich patient', 'error');
        }
    } catch (err) {
        showAlert('Connection error. Please try again.', 'error');
    } finally {
        btn.textContent = originalText;
        btn.disabled = false;
    }
}

// ===== Alert Management =====

async function markAlertRead(alertId) {
    try {
        const response = await apiRequest(`/alerts/${alertId}/read`, {
            method: 'POST'
        });
        
        if (response.ok) {
            const alertRow = document.querySelector(`[data-alert-id="${alertId}"]`);
            if (alertRow) {
                alertRow.classList.add('read');
                const badge = alertRow.querySelector('.badge-new');
                if (badge) badge.remove();
            }
        }
    } catch (err) {
        console.error('Failed to mark alert as read:', err);
    }
}

async function dismissAlert(alertId) {
    try {
        const response = await apiRequest(`/alerts/${alertId}`, {
            method: 'DELETE'
        });
        
        if (response.ok) {
            const alertRow = document.querySelector(`[data-alert-id="${alertId}"]`);
            if (alertRow) {
                alertRow.style.animation = 'fadeOut 0.3s ease';
                setTimeout(() => alertRow.remove(), 300);
            }
            showAlert('Alert dismissed', 'success');
        }
    } catch (err) {
        showAlert('Failed to dismiss alert', 'error');
    }
}

// ===== Dashboard Charts =====

function initDashboardCharts() {
    const riskChart = document.getElementById('risk-chart');
    if (!riskChart) return;
    
    // Simple bar chart visualization using CSS
    const data = JSON.parse(riskChart.dataset.values || '[]');
    
    if (data.length === 0) return;
    
    const maxValue = Math.max(...data.map(d => d.value));
    
    riskChart.innerHTML = data.map(d => `
        <div style="display: flex; align-items: center; gap: 0.75rem; margin-bottom: 0.5rem;">
            <span style="width: 80px; font-size: 0.875rem; color: var(--text-secondary);">${d.label}</span>
            <div style="flex: 1; height: 24px; background: var(--bg-elevated); border-radius: 4px; overflow: hidden;">
                <div style="height: 100%; width: ${(d.value / maxValue) * 100}%; background: ${d.color}; border-radius: 4px; transition: width 0.5s ease;"></div>
            </div>
            <span style="width: 60px; text-align: right; font-weight: 500;">${d.value}</span>
        </div>
    `).join('');
}

// ===== Patient Search & Filter =====

function initPatientSearch() {
    const searchInput = document.getElementById('patient-search');
    const filterSelect = document.getElementById('risk-filter');
    
    if (!searchInput) return;
    
    let debounceTimer;
    
    searchInput.addEventListener('input', (e) => {
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
            filterPatients();
        }, 300);
    });
    
    if (filterSelect) {
        filterSelect.addEventListener('change', filterPatients);
    }
}

function filterPatients() {
    const searchTerm = document.getElementById('patient-search')?.value.toLowerCase() || '';
    const riskFilter = document.getElementById('risk-filter')?.value || '';
    
    const rows = document.querySelectorAll('.patient-row');
    
    rows.forEach(row => {
        const name = row.dataset.name?.toLowerCase() || '';
        const risk = row.dataset.risk || '';
        
        const matchesSearch = name.includes(searchTerm);
        const matchesRisk = !riskFilter || risk === riskFilter;
        
        row.style.display = matchesSearch && matchesRisk ? '' : 'none';
    });
}

// ===== Initialize =====

document.addEventListener('DOMContentLoaded', function() {
    // Auth forms
    const loginForm = document.getElementById('login-form');
    if (loginForm) loginForm.addEventListener('submit', handleLogin);
    
    const registerForm = document.getElementById('register-form');
    if (registerForm) registerForm.addEventListener('submit', handleRegister);
    
    // Quick search
    const searchForm = document.getElementById('quick-search-form');
    if (searchForm) searchForm.addEventListener('submit', handleQuickSearch);
    
    // Patient form
    const patientForm = document.getElementById('patient-form');
    if (patientForm) patientForm.addEventListener('submit', handlePatientForm);
    
    // Batch upload
    initBatchUpload();
    
    // Dashboard charts
    initDashboardCharts();
    
    // Patient search
    initPatientSearch();
    
    // Reveal animations
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('revealed');
            }
        });
    }, { threshold: 0.1 });
    
    document.querySelectorAll('.reveal').forEach(el => observer.observe(el));
});

// Add CSS animations
const style = document.createElement('style');
style.textContent = `
    @keyframes slideIn {
        from { transform: translateX(100%); opacity: 0; }
        to { transform: translateX(0); opacity: 1; }
    }
    
    @keyframes fadeOut {
        from { opacity: 1; }
        to { opacity: 0; }
    }
    
    .loading-spinner {
        width: 24px;
        height: 24px;
        border: 2px solid var(--border);
        border-top-color: var(--blue);
        border-radius: 50%;
        animation: spin 0.8s linear infinite;
    }
    
    @keyframes spin {
        to { transform: rotate(360deg); }
    }
    
    .progress-bar {
        height: 4px;
        background: var(--bg-elevated);
        border-radius: 2px;
        overflow: hidden;
    }
    
    .progress-fill {
        height: 100%;
        background: var(--blue);
        transition: width 0.3s ease;
    }
    
    .sdoh-item {
        display: flex;
        justify-content: space-between;
        padding: 0.75rem;
        background: var(--bg-elevated);
        border-radius: 8px;
        font-size: 0.875rem;
        color: var(--text-secondary);
    }
    
    .dragover {
        border-color: var(--blue) !important;
        background: rgba(41, 151, 255, 0.1) !important;
    }
`;
document.head.appendChild(style);
