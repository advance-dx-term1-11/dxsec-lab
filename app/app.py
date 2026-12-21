import io
import os
import secrets
import smtplib
import sqlite3
import ssl
from datetime import date
from email.message import EmailMessage
from pathlib import Path

if __name__ == '__main__':
    from runtime import ensure_python
    ensure_python(__file__)

from flask import (Flask, Response, abort, flash, g, redirect, render_template,
                   request, session)
from werkzeug.security import check_password_hash, generate_password_hash

try:
    from PIL import Image, ImageOps
except ModuleNotFoundError as exc:
    if exc.name != "PIL":
        raise
    Image = ImageOps = None

app = Flask(__name__, static_folder=None)
app.config.update(SECRET_KEY=os.environ['SECRET_KEY'], SESSION_COOKIE_SAMESITE='Lax',
                  MAX_CONTENT_LENGTH=3*1024**2, DATABASE=Path(app.root_path)/'records.db')
RESULTS = ('正常', '要注意', '異常')


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(app.config['DATABASE'])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close(error):
    if 'db' in g:
        g.db.close()


def initialize():
    with app.app_context(), db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, digest TEXT);
        CREATE TABLE IF NOT EXISTS records(
          id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT, equipment TEXT,
          day TEXT, result TEXT, notes TEXT, photo BLOB, pending TEXT);
        """)
        for name in ('admin', 'staff1', 'staff2'):
            if con.execute('SELECT 1 FROM users WHERE name=?', (name,)).fetchone():
                continue
            value = os.getenv(name.upper()+'_PASSWORD')
            if not value:
                value = secrets.token_urlsafe(12)
                print('初回ログイン', name, value, flush=True)
            con.execute('INSERT INTO users VALUES (?,?)', (name, generate_password_hash(value)))


@app.before_request
def authorize():
    if request.endpoint is None:
        return
    g.user = session.get('user')
    g.admin = g.user == 'admin'
    if request.endpoint not in ('login', 'ping') and not g.user:
        return redirect('/login')
    if request.endpoint in ('admin', 'delete', 'retry') and not g.admin:
        abort(403)
    if request.method == 'POST' and (not session.get('csrf') or
            request.form.get('csrf') != session['csrf']):
        abort(403)
    if 'rid' in request.view_args:
        g.row = db().execute('SELECT * FROM records WHERE id=?',
                             (request.view_args['rid'],)).fetchone()
        if not g.row:
            abort(404)
        if not g.admin and g.row['owner'] != g.user:
            abort(403)


@app.after_request
def private(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    return response


@app.get('/ping')
def ping():
    return {'status': 'ok', 'version': os.getenv('APP_VERSION')}


@app.route('/login', methods=['GET','POST'])
def login():
    session.setdefault('csrf', secrets.token_urlsafe())
    if request.method == 'POST':
        row = db().execute('SELECT * FROM users WHERE name=?', (request.form['name'],)).fetchone()
        if row and check_password_hash(row['digest'], request.form['password']):
            session.clear()
            session.update(user=row['name'], csrf=secrets.token_urlsafe())
            return redirect('/')
        flash('ユーザー名またはパスワードが違います')
    return render_template('index.html', mode='login')


@app.post('/logout')
def logout():
    session.clear()
    return redirect('/login')


@app.get('/admin')
def admin():
    return index()


@app.get('/')
@app.get('/api/records')
def index():
    q = request.args.get('q','').strip()
    rows = db().execute("""SELECT id,owner,equipment,day,result,notes,
        pending IS NOT NULL AS unsent, photo IS NOT NULL AS has_photo FROM records
        WHERE (? OR owner=?) AND instr(lower(equipment),lower(?))>0
        ORDER BY day DESC,id DESC""", (g.admin,g.user,q)).fetchall()
    if request.path == '/api/records':
        return app.json.response([dict(row) for row in rows])
    return render_template('index.html', mode='list', rows=rows, q=q)


def picture():
    upload = request.files.get('photo')
    if not upload or not upload.filename:
        return g.row['photo'] if 'row' in g else None
    kind = {'.jpg':'JPEG','.jpeg':'JPEG','.png':'PNG','.webp':'WEBP'}.get(
        Path(upload.filename).suffix.lower())
    data = upload.read(2*1024**2+1)
    if len(data)>2*1024**2:
        abort(413)
    if not kind:
        abort(400)
    if Image is None:
        abort(503)
    try:
        with Image.open(io.BytesIO(data), formats=[kind]) as im:
            if im.width*im.height > 24000000:
                abort(400)
            im.thumbnail((1600,1600))
            image = ImageOps.exif_transpose(im).convert('RGB')
            image.info.clear()
            out = io.BytesIO()
            image.save(out,'JPEG',quality=86)
            return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        abort(400)


def notify(rid):
    row = db().execute('SELECT * FROM records WHERE id=? AND pending IS NOT NULL',(rid,)).fetchone()
    if not row:
        return
    try:
        msg = EmailMessage()
        msg['To'] = os.environ['ADMIN_EMAIL']
        msg['From'] = os.environ['SMTP_FROM']
        msg['Subject'] = f'設備点検で異常を検出 #{rid}'
        msg.set_content(f"{row['equipment']} / {row['day']} / {row['owner']}\n{row['notes']}")
        with smtplib.SMTP(os.environ['SMTP_HOST'], int(os.getenv('SMTP_PORT','587')), timeout=5) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv('SMTP_USER'):
                smtp.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
            smtp.send_message(msg)
    except (KeyError, OSError, ValueError, smtplib.SMTPException):
        flash('メール未送信。管理者は SMTP 設定を確認して再送してください。')
        return
    with db() as con:
        con.execute('UPDATE records SET pending=NULL WHERE id=? AND pending=?',(rid,row['pending']))
    flash('管理者宛のメールを送信しました')


@app.post('/records/<int:rid>/retry')
def retry(rid):
    notify(rid)
    return redirect(f'/records/{rid}')


@app.route('/new', methods=['GET','POST'])
@app.route('/records/<int:rid>/edit', methods=['GET','POST'])
def edit(rid=None):
    if g.admin:
        abort(403)
    if request.method == 'GET':
        return render_template('index.html',mode='form',r=g.get('row') or
                               dict(day=date.today().isoformat()), results=RESULTS)
    name, day, result, notes = (request.form[k].strip() for k in ('equipment','day','result','notes'))
    try:
        day = date.fromisoformat(day).isoformat()
    except ValueError:
        abort(400)
    if not name or len(name)>120 or result not in RESULTS or len(notes)>4000:
        abort(400)
    alert = result == '異常' and (rid is None or g.row['result'] != '異常')
    pending = None
    if result == '異常':
        pending = secrets.token_hex(16) if alert else g.row['pending']
    values = (name,day,result,notes,picture(),pending)
    with db() as con:
        if rid is None:
            rid = con.execute("""INSERT INTO records
                (equipment,day,result,notes,photo,pending,owner) VALUES(?,?,?,?,?,?,?)""",
                values+(g.user,)).lastrowid
        else:
            con.execute("""UPDATE records SET equipment=?,day=?,result=?,notes=?,photo=?,pending=?
                        WHERE id=? AND owner=?""", values+(rid,g.user))
    flash('保存しました')
    if alert:
        notify(rid)
    return redirect(f'/records/{rid}')


@app.get('/records/<int:rid>')
def detail(rid):
    return render_template('index.html',mode='detail',r=g.row)


@app.get('/records/<int:rid>/photo')
def photo(rid):
    if not g.row['photo']:
        abort(404)
    return Response(g.row['photo'],mimetype='image/jpeg')


@app.post('/records/<int:rid>/delete')
def delete(rid):
    with db() as con:
        con.execute('DELETE FROM records WHERE id=?',(rid,))
    flash('削除しました')
    return redirect('/')


if __name__ == '__main__':
    initialize()
    app.run(host='127.0.0.1', port=8080, debug=False)
