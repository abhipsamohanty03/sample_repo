from flask import Flask, render_template, request, redirect, url_for, session, g, flash, jsonify
import sqlite3
import os
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data.db')

app = Flask(__name__)
app.secret_key = 'dev_secret_for_demo'


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db


def init_db():
    db = get_db()
    cur = db.cursor()
    cur.executescript('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        role TEXT,
        name TEXT,
        email TEXT,
        phone TEXT,
        notif_channel TEXT DEFAULT 'inapp'
    );

    CREATE TABLE IF NOT EXISTS assessments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        created_at TEXT,
        vata REAL,
        pitta REAL,
        kapha REAL,
        raw_answers TEXT
    );

    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER,
        therapist_id INTEGER,
        scheduled_at TEXT,
        status TEXT,
        notes TEXT,
        feedback TEXT,
        rating INTEGER DEFAULT NULL,
        progress INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        message TEXT,
        created_at TEXT,
        read INTEGER DEFAULT 0
    );
    ''')
    db.commit()

    # seed demo users if not present
    cur.execute("SELECT COUNT(*) as c FROM users")
    if cur.fetchone()['c'] == 0:
        cur.executemany('INSERT INTO users (username,password,role,name,email,notif_channel) VALUES (?,?,?,?,?,?)', [
            ('admin','admin','admin','Center Admin','admin@example.com','inapp'),
            ('therapist1','therapist','therapist','Therapist One','therapist@example.com','inapp'),
            ('patient1','patient','patient','Patient One','patient@example.com','inapp'),
        ])
        db.commit()

    # Try lightweight migrations for older DBs created before these columns existed
    try:
        cur.execute("ALTER TABLE users ADD COLUMN notif_channel TEXT DEFAULT 'inapp'")
    except Exception:
        pass
    try:
        cur.execute("ALTER TABLE users ADD COLUMN email TEXT")
    except Exception:
        pass
    try:
        cur.execute("ALTER TABLE users ADD COLUMN phone TEXT")
    except Exception:
        pass
    try:
        cur.execute("ALTER TABLE sessions ADD COLUMN rating INTEGER DEFAULT NULL")
    except Exception:
        pass
    try:
        cur.execute("ALTER TABLE sessions ADD COLUMN progress INTEGER DEFAULT 0")
    except Exception:
        pass
    db.commit()


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def query_db(query, args=(), one=False):
    cur = get_db().execute(query, args)
    rv = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv


def add_notification(user_id, message):
    db = get_db()
    # Insert in-app notification
    db.execute('INSERT INTO notifications (user_id,message,created_at) VALUES (?,?,?)',
               (user_id, message, datetime.utcnow().isoformat()))
    db.commit()
    # Get user preference and optionally send email/SMS
    user = query_db('SELECT * FROM users WHERE id=?', (user_id,), one=True)
    if user:
        channel = user['notif_channel'] or 'inapp'
        if channel in ('email','both') and user.get('email'):
            try:
                send_email(user['email'], 'AyurSutra notification', message)
            except Exception:
                pass
        if channel in ('sms','both') and user.get('phone'):
            try:
                send_sms(user['phone'], message)
            except Exception:
                pass


DOSHA_SPLIT = {
    1: ('Vata','Pitta'),
    2: ('Pitta','Kapha'),
    3: ('Pitta','Kapha'),
    4: ('Vata','Pitta'),
    5: ('Vata','Pitta'),
    6: ('Vata','Pitta','Kapha'),
    7: ('Pitta','Kapha'),
    8: ('Vata','Pitta'),
    9: ('Vata','Kapha'),
    10: ('Pitta','Kapha')
}


def compute_dosha(answers):
    # answers: dict question->choice 'a'|'b'|'c'|'d'
    scores = {'Vata':0.0,'Pitta':0.0,'Kapha':0.0}
    for i in range(1,11):
        key = str(i)
        ans = answers.get(key)
        if not ans:
            continue
        if ans == 'a':
            scores['Vata'] += 1
        elif ans == 'b':
            scores['Pitta'] += 1
        elif ans == 'c':
            scores['Kapha'] += 1
        elif ans == 'd':
            split = DOSHA_SPLIT.get(i, ())
            if len(split) == 2:
                scores[split[0]] += 0.5
                scores[split[1]] += 0.5
            elif len(split) == 3:
                amount = 1.0/3.0
                for s in split:
                    scores[s] += amount
    return scores


# --- Notification helpers (optional external integrations) ---
def send_email(to_address, subject, body):
    # Minimal optional SMTP sending if environment vars are set. For demo we just print.
    import os, smtplib
    SMTP_HOST = os.environ.get('SMTP_HOST')
    SMTP_PORT = int(os.environ.get('SMTP_PORT', '0') or 0)
    SMTP_USER = os.environ.get('SMTP_USER')
    SMTP_PASS = os.environ.get('SMTP_PASS')
    if not SMTP_HOST:
        print(f"[email stub] to={to_address} subject={subject} body={body}")
        return
    # Basic send — no TLS/advanced config included in demo
    msg = f"Subject: {subject}\n\n{body}"
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT or 25) as s:
        if SMTP_USER and SMTP_PASS:
            s.login(SMTP_USER, SMTP_PASS)
        s.sendmail(SMTP_USER or 'noreply@example.com', [to_address], msg)


def send_sms(to_number, message):
    # Placeholder: if TWILIO creds set, you can integrate. Here we just print to console.
    import os
    TW_SID = os.environ.get('TWILIO_SID')
    TW_TOKEN = os.environ.get('TWILIO_TOKEN')
    TW_FROM = os.environ.get('TWILIO_FROM')
    if not (TW_SID and TW_TOKEN and TW_FROM):
        print(f"[sms stub] to={to_number} msg={message}")
        return
    # If desired, integrate Twilio here (not included in demo to avoid secrets).


@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']
        user = query_db('SELECT * FROM users WHERE username=? AND password=? AND role=?', (username, password, role), one=True)
        if user:
            session['user'] = {'id': user['id'], 'username': user['username'], 'role': user['role'], 'name': user['name']}
            add_notification(user['id'], 'Welcome back, {}!'.format(user['name']))
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid credentials or role')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('login'))


@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect(url_for('login'))
    user = session['user']
    user_id = user['id']
    role = user['role']
    notifs = query_db('SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 10', (user_id,))
    if role == 'patient':
        sessions = query_db('SELECT s.*, u.name as therapist_name FROM sessions s LEFT JOIN users u ON s.therapist_id=u.id WHERE patient_id=? ORDER BY scheduled_at', (user_id,))
        return render_template('dashboard_patient.html', user=user, notifs=notifs, sessions=sessions)
    elif role == 'therapist':
        sessions = query_db('SELECT s.*, p.name as patient_name FROM sessions s LEFT JOIN users p ON s.patient_id=p.id WHERE therapist_id=? ORDER BY scheduled_at', (user_id,))
        return render_template('dashboard_therapist.html', user=user, notifs=notifs, sessions=sessions)
    else:
        # admin
        users = query_db('SELECT * FROM users')
        sessions = query_db('SELECT s.*, p.name as patient_name, t.name as therapist_name FROM sessions s LEFT JOIN users p ON s.patient_id=p.id LEFT JOIN users t ON s.therapist_id=t.id ORDER BY scheduled_at')
        return render_template('dashboard_admin.html', user=user, notifs=notifs, users=users, sessions=sessions)


@app.route('/assessment', methods=['GET', 'POST'])
def assessment():
    if 'user' not in session or session['user']['role'] != 'patient':
        return redirect(url_for('login'))
    user = session['user']
    if request.method == 'POST':
        answers = {str(i): request.form.get(str(i)) for i in range(1,11)}
        scores = compute_dosha(answers)
        db = get_db()
        db.execute('INSERT INTO assessments (user_id,created_at,vata,pitta,kapha,raw_answers) VALUES (?,?,?,?,?,?)',
                   (user['id'], datetime.utcnow().isoformat(), scores['Vata'], scores['Pitta'], scores['Kapha'], str(answers)))
        db.commit()
        add_notification(user['id'], 'Prakriti assessment completed.')
        return render_template('assessment.html', user=user, submitted=True, scores=scores)
    return render_template('assessment.html', user=user, submitted=False)


@app.route('/schedule', methods=['GET', 'POST'])
def schedule():
    if 'user' not in session:
        return redirect(url_for('login'))
    user = session['user']
    db = get_db()
    if request.method == 'POST':
        # allow patient to request session; choose therapist and datetime if provided
        if user['role'] == 'patient':
            therapist_id = request.form.get('therapist_id') or None
            if therapist_id == '':
                therapist_id = None
            else:
                try:
                    therapist_id = int(therapist_id)
                except Exception:
                    therapist_id = None

            scheduled_at = request.form.get('scheduled_at')
            if scheduled_at:
                # convert HTML5 datetime-local (local) to ISO
                try:
                    when = datetime.fromisoformat(scheduled_at)
                except Exception:
                    when = (datetime.utcnow() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
            else:
                when = (datetime.utcnow() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)

            db.execute('INSERT INTO sessions (patient_id,therapist_id,scheduled_at,status,notes) VALUES (?,?,?,?,?)',
                       (user['id'], therapist_id, when.isoformat(), 'scheduled', request.form.get('notes','')))
            db.commit()
            add_notification(user['id'], f'Therapy scheduled on {when.date()} at {when.time().strftime("%H:%M")}.')
            if therapist_id:
                add_notification(therapist_id, f'New therapy scheduled for {user["name"]} on {when.date()}.')
            return redirect(url_for('dashboard'))
        else:
            flash('Only patients can schedule sessions via this form.')
    therapists = query_db("SELECT * FROM users WHERE role='therapist'")
    return render_template('schedule.html', user=user, therapists=therapists)


@app.route('/session/<int:sid>/feedback', methods=['POST'])
def session_feedback(sid):
    if 'user' not in session:
        return jsonify({'ok': False}), 403
    fb = request.form.get('feedback')
    rating = request.form.get('rating')
    db = get_db()
    # update feedback, mark completed and optionally set rating
    if rating:
        try:
            r = int(rating)
        except Exception:
            r = None
    else:
        r = None
    if r is not None:
        db.execute('UPDATE sessions SET feedback=?, status=?, rating=?, progress=? WHERE id=?', (fb, 'completed', r, 100, sid))
    else:
        db.execute('UPDATE sessions SET feedback=?, status=?, progress=? WHERE id=?', (fb, 'completed', 100, sid))
    db.commit()
    # create notification for therapist/patient
    s = query_db('SELECT * FROM sessions WHERE id=?', (sid,), one=True)
    if s:
        add_notification(s['patient_id'], 'Feedback recorded for your session.')
        if s['therapist_id']:
            add_notification(s['therapist_id'], 'Patient feedback submitted.')
    return redirect(url_for('dashboard'))


@app.route('/session/<int:sid>/update', methods=['POST'])
def session_update(sid):
    if 'user' not in session:
        return redirect(url_for('login'))
    user = session['user']
    # only therapist or admin can update
    if user['role'] not in ('therapist','admin'):
        flash('Not authorized')
        return redirect(url_for('dashboard'))
    status = request.form.get('status')
    progress = request.form.get('progress')
    try:
        prog = int(progress)
    except Exception:
        prog = None
    db = get_db()
    if prog is not None:
        db.execute('UPDATE sessions SET status=?, progress=? WHERE id=?', (status, prog, sid))
    else:
        db.execute('UPDATE sessions SET status=? WHERE id=?', (status, sid))
    db.commit()
    s = query_db('SELECT * FROM sessions WHERE id=?', (sid,), one=True)
    if s:
        # notify patient
        add_notification(s['patient_id'], f'Session status updated to {status} (progress {prog or "-"}%).')
    return redirect(url_for('dashboard'))


@app.route('/notifications/markread/<int:nid>')
def mark_read(nid):
    db = get_db()
    db.execute('UPDATE notifications SET read=1 WHERE id=?', (nid,))
    db.commit()
    return redirect(url_for('dashboard'))


@app.route('/api/updates')
def api_updates():
    if 'user' not in session:
        return jsonify({})
    uid = session['user']['id']
    notifs = query_db('SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 10', (uid,))
    # simple session change detection: return reload true if there's any unread notification
    unread = any([n['read']==0 for n in notifs])
    payload = {'notifications':[dict(n) for n in notifs], 'reload': False}
    # if unread notifications exist, update the list but do not force reload
    return jsonify(payload)


@app.route('/calendar')
def calendar_page():
    if 'user' not in session:
        return redirect(url_for('login'))
    return render_template('calendar.html', user=session['user'])


@app.route('/api/sessions', methods=['GET','POST'])
def api_sessions():
    if 'user' not in session:
        return jsonify([]), 403
    user = session['user']
    db = get_db()
    if request.method == 'GET':
        # return sessions for this user
        if user['role']=='admin':
            rows = query_db('SELECT s.*, p.name as patient_name, t.name as therapist_name FROM sessions s LEFT JOIN users p ON s.patient_id=p.id LEFT JOIN users t ON s.therapist_id=t.id')
        elif user['role']=='therapist':
            rows = query_db('SELECT s.*, p.name as patient_name FROM sessions s LEFT JOIN users p ON s.patient_id=p.id WHERE therapist_id=?', (user['id'],))
        else:
            rows = query_db('SELECT s.*, u.name as therapist_name FROM sessions s LEFT JOIN users u ON s.therapist_id=u.id WHERE patient_id=?', (user['id'],))
        events = []
        for r in rows:
            title = f"Session: {r['patient_name'] if r['patient_id'] else 'Patient'}"
            if user['role']=='patient':
                title = f"{r['therapist_name'] or 'Therapist'}"
            color = '#7bd389' if r['status']=='scheduled' else ('#ffd166' if r['status']=='in_progress' else '#8ecae6')
            events.append({'id': r['id'], 'title': title, 'start': r['scheduled_at'], 'color': color, 'status': r['status'], 'progress': r.get('progress',0)})
        return jsonify(events)

    # POST create new session
    data = request.get_json() or {}
    therapist_id = data.get('therapist_id')
    patient_id = data.get('patient_id')
    notes = data.get('notes') or ''
    scheduled_at = data.get('scheduled_at')
    if not scheduled_at:
        return jsonify({'error':'scheduled_at required'}), 400
    try:
        when = datetime.fromisoformat(scheduled_at)
    except Exception:
        when = datetime.utcnow()
    # if current user is patient and patient_id not provided, set it
    if user['role']=='patient':
        patient_id = user['id']
    if therapist_id == '' or therapist_id is None:
        therapist_id = None
    try:
        if therapist_id is not None:
            therapist_id = int(therapist_id)
    except Exception:
        therapist_id = None

    cur = db.cursor()
    cur.execute('INSERT INTO sessions (patient_id,therapist_id,scheduled_at,status,notes) VALUES (?,?,?,?,?)',
                (patient_id, therapist_id, when.isoformat(), 'scheduled', notes))
    db.commit()
    sid = cur.lastrowid
    # notify involved parties
    if patient_id:
        add_notification(patient_id, f'New session scheduled on {when.isoformat()}')
    if therapist_id:
        add_notification(therapist_id, f'New session assigned on {when.isoformat()}')
    return jsonify({'ok':True,'id':sid}), 201


@app.route('/api/sessions/<int:sid>', methods=['PUT'])
def api_session_update(sid):
    if 'user' not in session:
        return jsonify({'error':'auth'}), 403
    data = request.get_json() or {}
    db = get_db()
    s = query_db('SELECT * FROM sessions WHERE id=?', (sid,), one=True)
    if not s:
        return jsonify({'error':'not found'}), 404
    fields = []
    params = []
    if 'scheduled_at' in data:
        try:
            when = datetime.fromisoformat(data['scheduled_at'])
            fields.append('scheduled_at=?')
            params.append(when.isoformat())
        except Exception:
            pass
    if 'status' in data:
        fields.append('status=?')
        params.append(data['status'])
    if 'progress' in data:
        try:
            p = int(data['progress'])
            fields.append('progress=?')
            params.append(p)
        except Exception:
            pass
    if not fields:
        return jsonify({'ok':False,'msg':'no changes'}), 400
    params.append(sid)
    db.execute('UPDATE sessions SET ' + ','.join(fields) + ' WHERE id=?', params)
    db.commit()
    # notify patient of update
    s2 = query_db('SELECT * FROM sessions WHERE id=?', (sid,), one=True)
    if s2:
        if s2['patient_id']:
            add_notification(s2['patient_id'], f'Your session updated: status={s2["status"]} progress={s2.get("progress",0)}')
    return jsonify({'ok':True})


if __name__ == '__main__':
    # ensure DB
    if not os.path.exists(DB_PATH):
        open(DB_PATH, 'a').close()
    with app.app_context():
        init_db()
    app.run(debug=True)
