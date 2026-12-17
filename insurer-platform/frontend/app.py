"""
ProGen Health Adherence Platform - Flask Frontend Application
"""
import secrets
from flask import Flask, render_template, redirect, url_for, request, session, flash, jsonify
from functools import wraps
import httpx
import os

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_urlsafe(32)

# Backend API URL (FastAPI backend runs on port 8003)
API_URL = os.environ.get('API_URL', 'http://localhost:8003')


def login_required(f):
    """Decorator to require login for protected routes"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'token' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def get_headers():
    """Get authorization headers for API calls"""
    token = session.get('token')
    if token:
        return {'Authorization': f'Bearer {token}'}
    return {}


async def api_call(method, endpoint, data=None, files=None):
    """Make API call to backend"""
    url = f"{API_URL}{endpoint}"
    headers = get_headers()
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            if method == 'GET':
                response = await client.get(url, headers=headers)
            elif method == 'POST':
                if files:
                    response = await client.post(url, headers=headers, files=files)
                else:
                    response = await client.post(url, headers=headers, json=data)
            elif method == 'PUT':
                response = await client.put(url, headers=headers, json=data)
            elif method == 'DELETE':
                response = await client.delete(url, headers=headers)
            else:
                return None, "Invalid method"
            
            if response.status_code == 401:
                session.clear()
                return None, "Session expired. Please log in again."
            
            return response.json(), None
        except httpx.HTTPError as e:
            return None, str(e)


# ============ AUTH ROUTES ============

@app.route('/')
def index():
    """Landing page or redirect to dashboard if logged in"""
    if 'token' in session:
        return redirect(url_for('dashboard'))
    return render_template('landing.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login page"""
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        # Call login API
        import asyncio
        async def do_login():
            async with httpx.AsyncClient(timeout=30.0) as client:
                try:
                    response = await client.post(
                        f"{API_URL}/api/auth/login",
                        data={'username': email, 'password': password}
                    )
                    return response
                except httpx.HTTPError as e:
                    return None
        
        response = asyncio.run(do_login())
        
        if response and response.status_code == 200:
            data = response.json()
            session['token'] = data['access_token']
            
            # Get user info
            async def get_user():
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.get(
                        f"{API_URL}/api/auth/me",
                        headers={'Authorization': f'Bearer {data["access_token"]}'}
                    )
                    return resp.json() if resp.status_code == 200 else None
            
            user_info = asyncio.run(get_user())
            if user_info:
                session['user'] = user_info
            
            flash('Welcome back!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password.', 'error')
    
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    """Registration page"""
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        company_name = request.form.get('company_name')
        full_name = request.form.get('full_name')
        
        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return render_template('register.html')
        
        # Call register API
        import asyncio
        async def do_register():
            async with httpx.AsyncClient(timeout=30.0) as client:
                try:
                    response = await client.post(
                        f"{API_URL}/api/auth/register",
                        json={
                            'email': email,
                            'password': password,
                            'company_name': company_name,
                            'full_name': full_name
                        }
                    )
                    return response
                except httpx.HTTPError as e:
                    return None
        
        response = asyncio.run(do_register())
        
        if response and response.status_code == 201:
            flash('Account created successfully! Please log in.', 'success')
            return redirect(url_for('login'))
        elif response:
            try:
                error = response.json().get('detail', 'Registration failed.')
            except:
                error = f'Registration failed (Status: {response.status_code})'
            flash(error, 'error')
        else:
            flash('Connection error. Please try again.', 'error')
    
    return render_template('register.html')


@app.route('/logout')
def logout():
    """Logout and clear session"""
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))


# ============ DASHBOARD ROUTES ============

@app.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard"""
    import asyncio
    
    async def get_dashboard_data():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get stats
            stats_resp = await client.get(f"{API_URL}/api/dashboard/stats", headers=headers)
            stats = stats_resp.json() if stats_resp.status_code == 200 else {}
            
            # Get recent activity
            activity_resp = await client.get(f"{API_URL}/api/dashboard/recent-activity?limit=5", headers=headers)
            activity = activity_resp.json() if activity_resp.status_code == 200 else []
            
            # Get alert count
            alerts_resp = await client.get(f"{API_URL}/api/alerts/count", headers=headers)
            alerts = alerts_resp.json() if alerts_resp.status_code == 200 else {'unread_count': 0}
            
            return stats, activity, alerts
    
    stats, activity, alerts = asyncio.run(get_dashboard_data())
    
    return render_template('dashboard.html', 
                          stats=stats, 
                          activity=activity, 
                          alerts=alerts,
                          user=session.get('user', {}))


# ============ PATIENT ROUTES ============

@app.route('/patients')
@login_required
def patients():
    """Patient list page"""
    import asyncio
    
    search = request.args.get('search', '')
    risk_level = request.args.get('risk_level', '')
    page = int(request.args.get('page', 1))
    
    async def get_patients_and_queue():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            params = {'skip': (page - 1) * 50, 'limit': 50}
            if search:
                params['search'] = search
            if risk_level:
                params['risk_level'] = risk_level
            
            # Get patients
            patients_resp = await client.get(f"{API_URL}/api/patients", headers=headers, params=params)
            patients = patients_resp.json() if patients_resp.status_code == 200 else []
            
            # Get enrichment queue status
            queue_resp = await client.get(f"{API_URL}/api/enrichment-queue/status", headers=headers)
            queue_status = queue_resp.json() if queue_resp.status_code == 200 else {}
            
            return patients, queue_status
    
    patient_list, queue_status = asyncio.run(get_patients_and_queue())
    
    return render_template('patients.html', 
                          patients=patient_list,
                          queue_status=queue_status,
                          search=search,
                          risk_level=risk_level,
                          page=page,
                          user=session.get('user', {}))


# ============ ENRICHMENT QUEUE API ROUTES ============

@app.route('/api/enrichment-queue/status')
@login_required
def enrichment_queue_status():
    """Get enrichment queue status (proxied to backend)"""
    import asyncio
    
    async def get_status():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{API_URL}/api/enrichment-queue/status",
                headers=get_headers()
            )
            return resp.json() if resp.status_code == 200 else {}
    
    return jsonify(asyncio.run(get_status()))


@app.route('/api/enrichment-queue/initialize', methods=['POST'])
@login_required
def enrichment_queue_initialize():
    """Initialize enrichment queue"""
    import asyncio
    
    async def do_initialize():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{API_URL}/api/enrichment-queue/initialize",
                headers=get_headers()
            )
            return resp.json() if resp.status_code == 200 else {"error": "Failed to initialize queue"}
    
    return jsonify(asyncio.run(do_initialize()))


@app.route('/api/enrichment-queue/start', methods=['POST'])
@login_required
def enrichment_queue_start():
    """Start enrichment queue"""
    import asyncio
    
    async def do_start():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{API_URL}/api/enrichment-queue/start",
                headers=get_headers()
            )
            return resp.json() if resp.status_code == 200 else {"error": "Failed to start queue"}
    
    return jsonify(asyncio.run(do_start()))


@app.route('/api/enrichment-queue/pause', methods=['POST'])
@login_required
def enrichment_queue_pause():
    """Pause enrichment queue"""
    import asyncio
    
    async def do_pause():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{API_URL}/api/enrichment-queue/pause",
                headers=get_headers()
            )
            return resp.json() if resp.status_code == 200 else {"error": "Failed to pause queue"}
    
    return jsonify(asyncio.run(do_pause()))


@app.route('/api/enrichment-queue/stop', methods=['POST'])
@login_required
def enrichment_queue_stop():
    """Stop enrichment queue"""
    import asyncio
    
    async def do_stop():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{API_URL}/api/enrichment-queue/stop",
                headers=get_headers()
            )
            return resp.json() if resp.status_code == 200 else {"error": "Failed to stop queue"}
    
    return jsonify(asyncio.run(do_stop()))


@app.route('/api/enrichment-queue/reset', methods=['POST'])
@login_required
def enrichment_queue_reset():
    """Reset enrichment queue"""
    import asyncio
    
    async def do_reset():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{API_URL}/api/enrichment-queue/reset",
                headers=get_headers()
            )
            return resp.json() if resp.status_code == 200 else {"error": "Failed to reset queue"}
    
    return jsonify(asyncio.run(do_reset()))


@app.route('/patients/new', methods=['GET', 'POST'])
@login_required
def new_patient():
    """Add new patient page"""
    if request.method == 'POST':
        import asyncio
        
        patient_data = {
            'external_id': request.form.get('external_id'),
            'first_name': request.form.get('first_name'),
            'last_name': request.form.get('last_name'),
            'zip_code': request.form.get('zip_code'),
            'gender': request.form.get('gender'),
            'insurance_type': request.form.get('insurance_type'),
            'chronic_conditions': request.form.get('chronic_conditions', '').split(',') if request.form.get('chronic_conditions') else [],
            'current_medications': request.form.get('current_medications', '').split(',') if request.form.get('current_medications') else []
        }
        
        async def create_patient():
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{API_URL}/api/patients",
                    headers=get_headers(),
                    json=patient_data
                )
                return resp
        
        response = asyncio.run(create_patient())
        
        if response.status_code == 201:
            flash('Patient created successfully!', 'success')
            return redirect(url_for('patients'))
        else:
            flash('Failed to create patient.', 'error')
    
    return render_template('patient_form.html', patient=None, user=session.get('user', {}))


@app.route('/patients/<int:patient_id>')
@login_required
def patient_detail(patient_id):
    """Patient detail page"""
    import asyncio
    
    async def get_patient_data():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get patient
            patient_resp = await client.get(f"{API_URL}/api/patients/{patient_id}", headers=headers)
            patient = patient_resp.json() if patient_resp.status_code == 200 else None
            
            # Get assessments
            assessments_resp = await client.get(f"{API_URL}/api/patients/{patient_id}/assessments", headers=headers)
            assessments = assessments_resp.json() if assessments_resp.status_code == 200 else []
            
            return patient, assessments
    
    patient, assessments = asyncio.run(get_patient_data())
    
    if not patient:
        flash('Patient not found.', 'error')
        return redirect(url_for('patients'))
    
    return render_template('patient_detail.html', 
                          patient=patient, 
                          assessments=assessments,
                          user=session.get('user', {}))


@app.route('/patients/<int:patient_id>/enrich', methods=['POST'])
@login_required
def enrich_patient(patient_id):
    """Enrich patient with risk data"""
    import asyncio
    
    async def do_enrich():
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{API_URL}/api/patients/{patient_id}/enrich",
                headers=get_headers()
            )
            return resp
    
    response = asyncio.run(do_enrich())
    
    if response.status_code == 200:
        flash('Patient enriched successfully!', 'success')
    else:
        flash('Failed to enrich patient. Please try again.', 'error')
    
    return redirect(url_for('patient_detail', patient_id=patient_id))


# ============ QUICK SEARCH ROUTE ============

@app.route('/search')
@login_required
def quick_search():
    """Quick patient search/enrichment"""
    return render_template('quick_search.html', user=session.get('user', {}))


@app.route('/api/enrich-direct', methods=['POST'])
@login_required
def api_enrich_direct():
    """API endpoint for direct enrichment (AJAX)"""
    import asyncio
    
    data = request.json
    
    async def do_enrich():
        # No timeout - Gemini 4 parallel web searches can take variable time
        async with httpx.AsyncClient(timeout=None) as client:
            resp = await client.post(
                f"{API_URL}/api/patients/enrich-direct",
                headers=get_headers(),
                json=data
            )
            return resp
    
    try:
        response = asyncio.run(do_enrich())
        
        if response.status_code == 200:
            return jsonify(response.json())
        else:
            return jsonify({'error': 'Enrichment failed'}), response.status_code
    except Exception as e:
        print(f"[ENRICH] Timeout or error: {e}")
        return jsonify({'error': f'Enrichment timeout: {str(e)}'}), 504


# ============ COMMAND CENTER ROUTES ============

# Google Maps API Key (for frontend)
GOOGLE_MAPS_API_KEY = os.environ.get('GOOGLE_MAPS_API_KEY', '')

@app.route('/command-center')
@login_required
def command_center():
    """Geospatial Command Center - Hollywood-style healthcare map visualization"""
    return render_template('command_center.html', 
                          user=session.get('user', {}),
                          google_maps_key=GOOGLE_MAPS_API_KEY)


@app.route('/api/geo/<path:endpoint>', methods=['GET', 'POST'])
@login_required
def geo_proxy(endpoint):
    """Proxy geo API requests to backend"""
    print(f"[GEO PROXY] Received request for endpoint: {endpoint}")
    import asyncio
    
    async def call_geo_api():
        # Increased timeout for geo analysis which makes multiple API calls
        async with httpx.AsyncClient(timeout=180.0) as client:
            url = f"{API_URL}/api/geo/{endpoint}"
            
            if request.method == 'POST':
                resp = await client.post(url, headers=get_headers(), json=request.json)
            else:
                resp = await client.get(url, headers=get_headers(), params=request.args)
            
            return resp
    
    try:
        response = asyncio.run(call_geo_api())
        
        if response.status_code == 200:
            return jsonify(response.json())
        else:
            try:
                return jsonify(response.json()), response.status_code
            except:
                return jsonify({'error': 'Geo API request failed'}), response.status_code
    except Exception as e:
        print(f"[GEO PROXY] Error: {e}")
        return jsonify({'error': f'Geo API timeout or error: {str(e)}'}), 504


@app.route('/api/predictive/<path:endpoint>', methods=['GET', 'POST'])
@login_required
def predictive_proxy(endpoint):
    """Proxy predictive API requests to backend"""
    print(f"[PREDICTIVE PROXY] Received request for endpoint: {endpoint}")
    import asyncio
    
    async def call_predictive_api():
        async with httpx.AsyncClient(timeout=180.0) as client:
            url = f"{API_URL}/api/predictive/{endpoint}"
            
            if request.method == 'POST':
                resp = await client.post(url, headers=get_headers(), json=request.json)
            else:
                resp = await client.get(url, headers=get_headers(), params=request.args)
            
            return resp
    
    try:
        response = asyncio.run(call_predictive_api())
        
        if response.status_code == 200:
            return jsonify(response.json())
        else:
            try:
                return jsonify(response.json()), response.status_code
            except:
                return jsonify({'error': 'Predictive API request failed'}), response.status_code
    except Exception as e:
        print(f"[PREDICTIVE PROXY] Error: {e}")
        return jsonify({'error': f'Predictive API timeout or error: {str(e)}'}), 504


# ============ BATCH UPLOAD ROUTES ============

@app.route('/batch')
@login_required
def batch_uploads():
    """Batch upload list page"""
    import asyncio
    
    async def get_uploads():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(f"{API_URL}/api/batch/uploads", headers=get_headers())
            return resp.json() if resp.status_code == 200 else []
    
    uploads = asyncio.run(get_uploads())
    
    return render_template('batch.html', uploads=uploads, user=session.get('user', {}))


@app.route('/batch/upload', methods=['POST'])
@login_required
def upload_csv():
    """Handle CSV file upload"""
    import asyncio
    
    if 'file' not in request.files:
        flash('No file provided.', 'error')
        return redirect(url_for('batch_uploads'))
    
    file = request.files['file']
    if file.filename == '':
        flash('No file selected.', 'error')
        return redirect(url_for('batch_uploads'))
    
    async def do_upload():
        async with httpx.AsyncClient(timeout=60.0) as client:
            files = {'file': (file.filename, file.read(), 'text/csv')}
            resp = await client.post(
                f"{API_URL}/api/batch/upload",
                headers=get_headers(),
                files=files
            )
            return resp
    
    response = asyncio.run(do_upload())
    
    if response.status_code == 200:
        flash('File uploaded and processing started!', 'success')
    else:
        flash('Upload failed. Please check the file format.', 'error')
    
    return redirect(url_for('batch_uploads'))


@app.route('/api/batch/<int:batch_id>/progress')
@login_required
def batch_progress(batch_id):
    """Get batch progress (AJAX)"""
    import asyncio
    
    async def get_progress():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{API_URL}/api/batch/uploads/{batch_id}/progress",
                headers=get_headers()
            )
            return resp
    
    response = asyncio.run(get_progress())
    
    if response.status_code == 200:
        return jsonify(response.json())
    else:
        return jsonify({'error': 'Failed to get progress'}), response.status_code


@app.route('/api/batch/<int:batch_id>/delete', methods=['DELETE'])
@login_required
def delete_batch(batch_id):
    """Delete a batch upload and associated patients"""
    import asyncio
    
    async def do_delete():
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.delete(
                f"{API_URL}/api/batch/uploads/{batch_id}",
                headers=get_headers()
            )
            return resp
    
    response = asyncio.run(do_delete())
    
    if response.status_code == 200:
        return jsonify(response.json())
    else:
        return jsonify({'detail': 'Failed to delete batch'}), response.status_code


# ============ REPORTS ROUTES ============

@app.route('/reports')
@login_required
def reports():
    """Reports page"""
    return render_template('reports.html', user=session.get('user', {}))


@app.route('/reports/generate', methods=['POST'])
@login_required
def generate_report():
    """Generate a report"""
    import asyncio
    
    report_type = request.form.get('report_type')
    
    async def do_generate():
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{API_URL}/api/reports/generate",
                headers=get_headers(),
                json={'report_type': report_type}
            )
            return resp
    
    response = asyncio.run(do_generate())
    
    if response.status_code == 200:
        report_data = response.json()
        return render_template('report_view.html', 
                              report=report_data, 
                              user=session.get('user', {}))
    else:
        flash('Failed to generate report.', 'error')
        return redirect(url_for('reports'))


@app.route('/reports/export/<report_type>')
@login_required
def export_report(report_type):
    """Export report as CSV"""
    import asyncio
    from flask import Response
    
    async def do_export():
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.get(
                f"{API_URL}/api/reports/export/{report_type}",
                headers=get_headers()
            )
            return resp
    
    response = asyncio.run(do_export())
    
    if response.status_code == 200:
        return Response(
            response.content,
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename={report_type}_export.csv'}
        )
    else:
        flash('Export failed.', 'error')
        return redirect(url_for('reports'))


# ============ ALERTS ROUTES ============

@app.route('/alerts')
@login_required
def alerts():
    """Alerts page"""
    import asyncio
    
    async def get_alerts():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get alerts
            alerts_resp = await client.get(f"{API_URL}/api/alerts?limit=100", headers=headers)
            alerts_list = alerts_resp.json() if alerts_resp.status_code == 200 else []
            
            # Get summary
            summary_resp = await client.get(f"{API_URL}/api/alerts/summary", headers=headers)
            summary = summary_resp.json() if summary_resp.status_code == 200 else {}
            
            return alerts_list, summary
    
    alerts_list, summary = asyncio.run(get_alerts())
    
    return render_template('alerts.html', 
                          alerts=alerts_list, 
                          summary=summary,
                          user=session.get('user', {}))


@app.route('/alerts/<int:alert_id>/read', methods=['POST'])
@login_required
def mark_alert_read(alert_id):
    """Mark alert as read"""
    import asyncio
    
    async def do_mark():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.put(
                f"{API_URL}/api/alerts/{alert_id}/read",
                headers=get_headers()
            )
            return resp
    
    asyncio.run(do_mark())
    return redirect(url_for('alerts'))


@app.route('/alerts/check-risks', methods=['POST'])
@login_required
def check_risks():
    """Check for new risk alerts"""
    import asyncio
    
    async def do_check():
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{API_URL}/api/alerts/check-risks",
                headers=get_headers()
            )
            return resp
    
    response = asyncio.run(do_check())
    
    if response.status_code == 200:
        data = response.json()
        flash(f'Generated {data.get("alerts_created", 0)} new alerts.', 'success')
    else:
        flash('Failed to check risks.', 'error')
    
    return redirect(url_for('alerts'))


# ============ ANALYTICS ROUTES ============

@app.route('/analytics')
@login_required
def analytics():
    """Analytics dashboard"""
    import asyncio
    
    async def get_analytics_data():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get segments
            segments_resp = await client.get(f"{API_URL}/api/dashboard/segments", headers=headers)
            segments = segments_resp.json() if segments_resp.status_code == 200 else []
            
            # Get geographic
            geo_resp = await client.get(f"{API_URL}/api/dashboard/geographic", headers=headers)
            geographic = geo_resp.json() if geo_resp.status_code == 200 else []
            
            # Get trends
            trends_resp = await client.get(f"{API_URL}/api/dashboard/risk-trends?days=30", headers=headers)
            trends = trends_resp.json() if trends_resp.status_code == 200 else []
            
            return segments, geographic, trends
    
    segments, geographic, trends = asyncio.run(get_analytics_data())
    
    return render_template('analytics.html', 
                          segments=segments, 
                          geographic=geographic,
                          trends=trends,
                          user=session.get('user', {}))


# ============ SETTINGS ROUTES ============

@app.route('/settings')
@login_required
def settings():
    """Settings page"""
    return render_template('settings.html', user=session.get('user', {}))


@app.route('/settings/profile', methods=['POST'])
@login_required
def update_profile():
    """Update user profile"""
    import asyncio
    
    data = {
        'full_name': request.form.get('full_name')
    }
    
    async def do_update():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.put(
                f"{API_URL}/api/auth/profile",
                headers=get_headers(),
                json=data
            )
            return resp
    
    response = asyncio.run(do_update())
    
    if response.status_code == 200:
        user_data = response.json()
        session['user'] = user_data
        flash('Profile updated successfully!', 'success')
    else:
        flash('Failed to update profile.', 'error')
    
    return redirect(url_for('settings'))


@app.route('/settings/company', methods=['POST'])
@login_required
def update_company():
    """Update company information"""
    import asyncio
    
    data = {
        'company_name': request.form.get('company_name'),
        'npi': request.form.get('npi')
    }
    
    async def do_update():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.put(
                f"{API_URL}/api/auth/company",
                headers=get_headers(),
                json=data
            )
            return resp
    
    response = asyncio.run(do_update())
    
    if response.status_code == 200:
        user_data = response.json()
        session['user'] = user_data
        flash('Company information updated!', 'success')
    else:
        flash('Failed to update company info.', 'error')
    
    return redirect(url_for('settings'))


@app.route('/settings/password', methods=['POST'])
@login_required
def change_password():
    """Change user password"""
    import asyncio
    
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if new_password != confirm_password:
        flash('New passwords do not match.', 'error')
        return redirect(url_for('settings'))
    
    data = {
        'current_password': current_password,
        'new_password': new_password
    }
    
    async def do_change():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.put(
                f"{API_URL}/api/auth/password",
                headers=get_headers(),
                json=data
            )
            return resp
    
    response = asyncio.run(do_change())
    
    if response.status_code == 200:
        flash('Password changed successfully!', 'success')
    else:
        flash('Failed to change password. Check your current password.', 'error')
    
    return redirect(url_for('settings'))


@app.route('/settings/alerts', methods=['POST'])
@login_required
def update_alert_preferences():
    """Update alert preferences"""
    import asyncio
    
    data = {
        'alert_high_risk': 'alert_high_risk' in request.form,
        'alert_batch_complete': 'alert_batch_complete' in request.form,
        'alert_intervention_due': 'alert_intervention_due' in request.form,
        'alert_email': 'alert_email' in request.form
    }
    
    async def do_update():
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.put(
                f"{API_URL}/api/auth/preferences",
                headers=get_headers(),
                json=data
            )
            return resp
    
    response = asyncio.run(do_update())
    
    if response.status_code == 200:
        flash('Alert preferences saved!', 'success')
    else:
        flash('Failed to save preferences.', 'error')
    
    return redirect(url_for('settings'))


# ============ STARS & HEDIS ROUTES ============

@app.route('/stars')
@login_required
def stars_dashboard():
    """CMS Stars Dashboard"""
    import asyncio
    
    async def get_stars_data():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get current rating
            rating_resp = await client.get(f"{API_URL}/api/stars/current-rating", headers=headers)
            rating = rating_resp.json() if rating_resp.status_code == 200 else None
            
            # Get opportunities
            opp_resp = await client.get(f"{API_URL}/api/stars/opportunities", headers=headers)
            opportunities = opp_resp.json() if opp_resp.status_code == 200 else []
            
            return rating, opportunities
    
    try:
        rating, opportunities = asyncio.run(get_stars_data())
    except:
        rating, opportunities = None, []
    
    # Build measures list from rating data
    measures = []
    if rating and 'measures' in rating:
        measures = rating['measures']
    
    return render_template('stars_dashboard.html',
                          rating=rating,
                          measures=measures,
                          opportunities=opportunities,
                          user=session.get('user', {}))


@app.route('/benchmarks')
@login_required
def benchmarks():
    """Industry Benchmarks Page"""
    import asyncio
    
    async def get_benchmark_data():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get national benchmarks
            bench_resp = await client.get(f"{API_URL}/api/benchmarks/national", headers=headers)
            benchmarks = bench_resp.json() if bench_resp.status_code == 200 else {}
            
            # Get gap analysis
            gap_resp = await client.get(f"{API_URL}/api/benchmarks/gap-analysis", headers=headers)
            gap_analysis = gap_resp.json() if gap_resp.status_code == 200 else {}
            
            return benchmarks, gap_analysis
    
    try:
        benchmark_data, gap_analysis = asyncio.run(get_benchmark_data())
    except:
        benchmark_data, gap_analysis = {}, {}
    
    # Default your_rates if not available
    your_rates = gap_analysis.get('your_rates', {
        'diabetes': 0.78,
        'rasa': 0.76,
        'statins': 0.74
    })
    
    # Default benchmarks
    benchmarks_default = {
        'diabetes': {'mean': 0.81, 'p75': 0.84, 'p90': 0.87},
        'rasa': {'mean': 0.81, 'p75': 0.84, 'p90': 0.87},
        'statins': {'mean': 0.77, 'p75': 0.81, 'p90': 0.84}
    }
    
    return render_template('benchmarks.html',
                          benchmarks=benchmark_data.get('benchmarks', benchmarks_default),
                          your_rates=your_rates,
                          gap_analysis=gap_analysis.get('gap_analysis', {}),
                          benchmark_type='national',
                          total_members_to_convert=gap_analysis.get('total_members_to_convert', 0),
                          projected_savings=gap_analysis.get('projected_savings', 0),
                          estimated_star_improvement=gap_analysis.get('estimated_star_improvement', '+0.0'),
                          user=session.get('user', {}))


@app.route('/claims')
@login_required
def claims_upload():
    """Claims Upload and PDC Analysis Page"""
    import asyncio
    
    async def get_claims_data():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get PDC summary
            pdc_resp = await client.get(f"{API_URL}/api/claims/pdc/population", headers=headers)
            pdc_data = pdc_resp.json() if pdc_resp.status_code == 200 else None
            
            # Get HEDIS measures
            hedis_resp = await client.get(f"{API_URL}/api/claims/hedis-measures", headers=headers)
            hedis_data = hedis_resp.json() if hedis_resp.status_code == 200 else None
            
            return pdc_data, hedis_data
    
    try:
        pdc_data, hedis_data = asyncio.run(get_claims_data())
    except:
        pdc_data, hedis_data = None, None
    
    # Default summary
    summary = {
        'total_members': 0,
        'total_claims': 0,
        'avg_pdc': 0,
        'non_adherent_members': 0
    }
    
    # Default PDC data structure
    pdc_default = {
        'diabetes': {'rate': 0.78, 'eligible': 0, 'adherent': 0},
        'rasa': {'rate': 0.76, 'eligible': 0, 'adherent': 0},
        'statins': {'rate': 0.74, 'eligible': 0, 'adherent': 0}
    }
    
    if pdc_data:
        summary = pdc_data.get('summary', summary)
        pdc_default = pdc_data.get('by_drug_class', pdc_default)
    
    return render_template('claims.html',
                          summary=summary,
                          pdc_data=pdc_default,
                          members=[],
                          page=1,
                          total_pages=1,
                          user=session.get('user', {}))


@app.route('/briefings')
@login_required
def briefings():
    """Intelligence Briefings Page"""
    import asyncio
    
    async def get_briefing_data():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get latest briefing
            brief_resp = await client.get(f"{API_URL}/api/briefings/latest", headers=headers)
            briefing = brief_resp.json() if brief_resp.status_code == 200 else None
            
            # Get priority members
            priority_resp = await client.get(f"{API_URL}/api/briefings/priority-members", headers=headers)
            priority_members = priority_resp.json() if priority_resp.status_code == 200 else []
            
            return briefing, priority_members
    
    try:
        briefing, priority_members = asyncio.run(get_briefing_data())
    except:
        briefing, priority_members = None, []
    
    # Build briefing object for template
    if briefing:
        briefing['priority_members'] = priority_members
    
    return render_template('briefings.html',
                          briefing=briefing,
                          history=[],
                          user=session.get('user', {}))


@app.route('/roi')
@login_required
def roi_calculator():
    """ROI Calculator Page"""
    import asyncio
    
    async def get_roi_data():
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = get_headers()
            
            # Get population stats for default values
            stats_resp = await client.get(f"{API_URL}/api/dashboard/stats", headers=headers)
            stats = stats_resp.json() if stats_resp.status_code == 200 else {}
            
            return stats
    
    try:
        stats = asyncio.run(get_roi_data())
    except:
        stats = {}
    
    # Default ROI summary
    roi_summary = {
        'total_savings': 0,
        'roi_ratio': 0,
        'stars_bonus': 0,
        'cost_per_member_saved': 0
    }
    
    return render_template('roi_calculator.html',
                          roi_summary=roi_summary,
                          population=stats.get('total_patients', 10000),
                          current_adherence=0.72,
                          target_adherence=0.82,
                          investment=500000,
                          user=session.get('user', {}))


# ============ PREDICTIVE ANALYTICS ROUTES ============

@app.route('/executive-dashboard')
@login_required
def executive_dashboard():
    """Executive Dashboard with AI predictions"""
    import asyncio
    
    zip_codes = request.args.get('zip_codes', '10001,10002,10003')
    data_source = request.args.get('data_source', 'census')  # 'census' or 'internet'
    
    async def get_executive_data():
        async with httpx.AsyncClient(timeout=120.0) as client:
            headers = get_headers()
            
            try:
                # Get executive summary with data_source
                summary_resp = await client.get(
                    f"{API_URL}/api/predictive/executive-summary",
                    headers=headers,
                    params={'zip_codes': zip_codes, 'data_source': data_source}
                )
                summary = summary_resp.json() if summary_resp.status_code == 200 else None
                
                # Get population health data
                zip_list = [z.strip() for z in zip_codes.split(',')]
                pop_resp = await client.post(
                    f"{API_URL}/api/predictive/population-health",
                    headers=headers,
                    json={'zip_codes': zip_list, 'data_source': data_source}
                )
                pop_health = pop_resp.json() if pop_resp.status_code == 200 else None
                
                return summary, pop_health
            except Exception as e:
                print(f"Error fetching executive data: {e}")
                return None, None
    
    summary, pop_health = asyncio.run(get_executive_data())
    
    risk_zones = pop_health.get('geographic_risk_zones', []) if pop_health else []
    
    return render_template('executive_dashboard.html',
                          summary=summary,
                          pop_health=pop_health,
                          risk_zones=risk_zones,
                          data_source=data_source,
                          user=session.get('user', {}))


@app.route('/predictive-analytics')
@login_required
def predictive_analytics():
    """Predictive Analytics page with disease predictions"""
    import asyncio
    
    zip_code = request.args.get('zip_code', '')
    data_source = request.args.get('data_source', 'census')  # 'census' or 'internet'
    
    prediction = None
    
    if zip_code:
        async def get_prediction():
            async with httpx.AsyncClient(timeout=120.0) as client:
                headers = get_headers()
                
                try:
                    resp = await client.post(
                        f"{API_URL}/api/predictive/predict/zip",
                        headers=headers,
                        json={
                            'zip_code': zip_code,
                            'include_costs': True,
                            'prediction_year': 2026,
                            'data_source': data_source
                        }
                    )
                    
                    if resp.status_code == 200:
                        return resp.json()
                    else:
                        print(f"Prediction error: {resp.status_code} - {resp.text}")
                        return None
                except Exception as e:
                    print(f"Error getting prediction: {e}")
                    return None
        
        prediction = asyncio.run(get_prediction())
    
    return render_template('predictive_analytics.html',
                          zip_code=zip_code,
                          data_source=data_source,
                          prediction=prediction,
                          user=session.get('user', {}))


@app.route('/care-gaps')
@login_required
def care_gaps():
    """Care Gap Identification page"""
    import asyncio
    
    zip_code = request.args.get('zip_code', '')
    data_source = request.args.get('data_source', 'census')  # 'census' or 'internet'
    
    gaps_data = None
    
    if zip_code:
        async def get_gaps():
            async with httpx.AsyncClient(timeout=120.0) as client:
                headers = get_headers()
                
                try:
                    resp = await client.get(
                        f"{API_URL}/api/predictive/care-gaps/{zip_code}",
                        headers=headers,
                        params={'data_source': data_source}
                    )
                    
                    if resp.status_code == 200:
                        return resp.json()
                    return None
                except Exception as e:
                    print(f"Error getting care gaps: {e}")
                    return None
        
        gaps_data = asyncio.run(get_gaps())
    
    return render_template('care_gaps.html',
                          zip_code=zip_code,
                          data_source=data_source,
                          gaps_data=gaps_data,
                          user=session.get('user', {}))


@app.route('/benchmark-comparison')
@login_required
def benchmark_comparison():
    """Benchmark Comparison page"""
    import asyncio
    
    zip_code = request.args.get('zip_code', '')
    data_source = request.args.get('data_source', 'census')  # 'census' or 'internet'
    
    benchmark_data = None
    
    if zip_code:
        async def get_benchmarks():
            async with httpx.AsyncClient(timeout=120.0) as client:
                headers = get_headers()
                
                try:
                    resp = await client.get(
                        f"{API_URL}/api/predictive/benchmark-comparison/{zip_code}",
                        headers=headers,
                        params={'data_source': data_source}
                    )
                    
                    if resp.status_code == 200:
                        return resp.json()
                    return None
                except Exception as e:
                    print(f"Error getting benchmarks: {e}")
                    return None
        
        benchmark_data = asyncio.run(get_benchmarks())
    
    return render_template('benchmark_comparison.html',
                          zip_code=zip_code,
                          data_source=data_source,
                          benchmark_data=benchmark_data,
                          user=session.get('user', {}))


# ============ API PROXY ROUTES ============
# These proxy frontend requests to the backend API

@app.route('/api/proxy/<path:endpoint>', methods=['GET', 'POST', 'PUT', 'DELETE'])
@login_required
def api_proxy(endpoint):
    """Proxy API requests to backend"""
    import asyncio
    
    async def do_proxy():
        async with httpx.AsyncClient(timeout=60.0) as client:
            headers = get_headers()
            url = f"{API_URL}/api/{endpoint}"
            
            if request.method == 'GET':
                resp = await client.get(url, headers=headers, params=request.args)
            elif request.method == 'POST':
                if request.files:
                    files = {}
                    for key, file in request.files.items():
                        files[key] = (file.filename, file.read(), file.content_type)
                    resp = await client.post(url, headers=headers, files=files)
                else:
                    resp = await client.post(url, headers=headers, json=request.get_json(silent=True))
            elif request.method == 'PUT':
                resp = await client.put(url, headers=headers, json=request.get_json(silent=True))
            elif request.method == 'DELETE':
                resp = await client.delete(url, headers=headers)
            
            return resp
    
    try:
        response = asyncio.run(do_proxy())
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
