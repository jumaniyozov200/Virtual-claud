from flask import Flask, render_template_string, redirect, url_for, request, flash, session, jsonify, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
import os, uuid, time

app = Flask(__name__)
app.secret_key = 'virtual_album_mega_v14'

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, "system_v14.db")
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ─── MODELLAR ─────────────────────────────────────────────────────────────────

class User(db.Model):
    id              = db.Column(db.Integer, primary_key=True)
    username        = db.Column(db.String(80), unique=True, nullable=False)
    password        = db.Column(db.String(255), nullable=False)
    is_admin        = db.Column(db.Boolean, default=False)
    is_blocked      = db.Column(db.Boolean, default=False)
    storage_limit_gb= db.Column(db.Integer, default=10)

class Album(db.Model):
    id       = db.Column(db.Integer, primary_key=True)
    user_id  = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name     = db.Column(db.String(120), nullable=False)

class FileAlbum(db.Model):
    id       = db.Column(db.Integer, primary_key=True)
    user_id  = db.Column(db.Integer, nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    album_id = db.Column(db.Integer, db.ForeignKey('album.id'), nullable=True)

class ShareLink(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    token      = db.Column(db.String(64), unique=True, nullable=False)
    user_id    = db.Column(db.Integer, nullable=False)
    filename   = db.Column(db.String(255), nullable=False)
    expires_at = db.Column(db.Float, nullable=False)  # unix timestamp

# ─── YORDAMCHILAR ─────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        user = User.query.get(session['user_id'])
        if user and user.is_blocked:
            session.clear()
            flash("Siz admin tomonidan bloklangansiz!")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_only(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('is_admin'):
            return "Taqiqlangan!", 403
        return f(*args, **kwargs)
    return decorated

def get_dir_size(path):
    total = 0
    if not os.path.exists(path): return 0
    for dirpath, _, filenames in os.walk(path):
        for f in filenames:
            total += os.path.getsize(os.path.join(dirpath, f))
    return total

def format_size(size):
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024: return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"

def file_type(name):
    ext = name.lower().rsplit('.', 1)[-1] if '.' in name else ''
    if ext in ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'svg']: return 'image'
    if ext in ['mp4', 'mov', 'avi', 'mkv', 'webm']:               return 'video'
    if ext in ['mp3', 'wav', 'ogg', 'flac', 'm4a']:               return 'audio'
    if ext in ['pdf']:                                              return 'pdf'
    if ext in ['zip', 'rar', '7z', 'tar', 'gz']:                  return 'archive'
    if ext in ['doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx']:     return 'office'
    return 'file'

# ─── STILLAR ──────────────────────────────────────────────────────────────────

CSS = """
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --bg:      #0d0d0f;
  --surface: #18181c;
  --card:    #1e1e24;
  --border:  rgba(255,255,255,0.08);
  --accent:  #7f77dd;
  --accent2: #5dcaa5;
  --text:    #f0f0f4;
  --muted:   #888896;
  --danger:  #e24b4a;
  --radius:  14px;
}
body { background: var(--bg); color: var(--text); font-family: 'Segoe UI', system-ui, sans-serif; min-height: 100vh; }

/* ── NAV ── */
.nav { display: flex; justify-content: space-between; align-items: center; padding: 0 36px; height: 60px; background: var(--surface); border-bottom: 1px solid var(--border); position: sticky; top: 0; z-index: 100; }
.nav-logo { font-size: 17px; font-weight: 600; display: flex; align-items: center; gap: 10px; }
.logo-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--accent); }
.nav-right { display: flex; align-items: center; gap: 18px; font-size: 14px; }
.avatar { width: 32px; height: 32px; border-radius: 50%; background: #3c3489; color: #afa9ec; display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 600; }
.nav-link { color: var(--muted); text-decoration: none; transition: color .2s; }
.nav-link:hover { color: var(--text); }
.nav-link.danger { color: #e24b4a44; }
.nav-link.danger:hover { color: var(--danger); }

/* ── SEARCH BAR ── */
.search-wrap { padding: 20px 36px 0; }
.search-row { display: flex; gap: 10px; align-items: center; }
.search-input { flex: 1; background: var(--surface); border: 1px solid var(--border); color: var(--text); border-radius: 10px; padding: 10px 16px; font-size: 14px; outline: none; transition: border-color .2s; }
.search-input:focus { border-color: var(--accent); }
.filter-select { background: var(--surface); border: 1px solid var(--border); color: var(--muted); border-radius: 10px; padding: 10px 12px; font-size: 13px; outline: none; cursor: pointer; }

/* ── STATS ── */
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 14px; padding: 20px 36px; }
.stat-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 18px 20px; }
.stat-label { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
.stat-val { font-size: 24px; font-weight: 600; }
.stat-sub { font-size: 11px; color: var(--muted); margin-top: 4px; }
.progress-track { background: rgba(255,255,255,0.06); border-radius: 4px; height: 4px; margin-top: 10px; }
.progress-fill { height: 4px; border-radius: 4px; background: var(--accent); }

/* ── ACTIONS ── */
.actions { display: flex; gap: 12px; padding: 0 36px 20px; flex-wrap: wrap; }
.btn { border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 10px; padding: 10px 18px; font-size: 14px; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 7px; transition: background .2s, border-color .2s; }
.btn:hover { background: var(--card); border-color: rgba(255,255,255,0.15); }
.btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.btn.primary:hover { opacity: .88; }
.btn.danger { border-color: #e24b4a44; color: var(--danger); }
.btn.danger:hover { background: rgba(226,75,74,.1); border-color: var(--danger); }

/* ── ALBUMS SECTION ── */
.section-title { font-size: 13px; font-weight: 500; color: var(--muted); padding: 0 36px; margin-bottom: 12px; letter-spacing: .04em; text-transform: uppercase; }
.albums-row { display: flex; gap: 10px; padding: 0 36px 20px; flex-wrap: wrap; }
.album-chip { background: var(--surface); border: 1px solid var(--border); border-radius: 20px; padding: 7px 14px; font-size: 13px; cursor: pointer; transition: border-color .2s, background .2s; white-space: nowrap; display: inline-flex; align-items: center; gap: 6px; text-decoration: none; color: var(--text); }
.album-chip:hover, .album-chip.active { border-color: var(--accent); background: rgba(127,119,221,.12); color: var(--accent); }
.album-chip .chip-count { font-size: 11px; color: var(--muted); }

/* ── FILE GRID ── */
.file-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 14px; padding: 0 36px 36px; }
.file-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; cursor: pointer; transition: border-color .2s, transform .15s; position: relative; }
.file-card:hover { border-color: rgba(255,255,255,0.18); transform: translateY(-2px); }
.file-thumb { height: 110px; display: flex; align-items: center; justify-content: center; font-size: 32px; background: var(--card); position: relative; overflow: hidden; }
.file-thumb img { width: 100%; height: 100%; object-fit: cover; }
.file-thumb .ft-icon { font-size: 36px; }
.thumb-video { background: #04342c; }
.thumb-audio { background: #412402; }
.thumb-pdf   { background: #4a1b0c; }
.thumb-archive { background: #26215c; }
.thumb-office{ background: #082040; }
.file-info { padding: 10px 12px; }
.file-name { font-size: 13px; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.file-meta { font-size: 11px; color: var(--muted); margin-top: 3px; }
.file-actions { display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; }
.file-btn { font-size: 11px; color: var(--muted); cursor: pointer; padding: 3px 7px; border-radius: 6px; border: 1px solid var(--border); background: transparent; transition: .15s; text-decoration: none; display: inline-block; }
.file-btn:hover { background: var(--card); color: var(--text); }
.file-btn.del:hover { border-color: var(--danger); color: var(--danger); }

/* ── UPLOAD PROGRESS ── */
#upload-progress { display: none; padding: 0 36px 16px; }
#up-track { background: rgba(255,255,255,0.06); border-radius: 5px; height: 6px; overflow: hidden; }
#up-fill { width: 0%; height: 100%; background: var(--accent); transition: width .1s; }
#up-label { font-size: 12px; color: var(--muted); margin-top: 6px; }

/* ── MODAL (LIGHTBOX) ── */
#lb { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.92); z-index: 9999; align-items: center; justify-content: center; flex-direction: column; }
#lb.open { display: flex; }
#lb img, #lb video { max-width: 90vw; max-height: 80vh; border-radius: 10px; object-fit: contain; }
#lb-close { position: absolute; top: 20px; right: 28px; font-size: 28px; cursor: pointer; color: var(--muted); }
#lb-close:hover { color: var(--text); }
#lb-name { color: var(--muted); font-size: 13px; margin-top: 12px; }

/* ── ALBUM MODAL ── */
#album-modal { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.7); z-index: 999; align-items: center; justify-content: center; }
#album-modal.open { display: flex; }
.modal-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 28px 32px; width: 340px; }
.modal-title { font-size: 16px; font-weight: 600; margin-bottom: 18px; }
.modal-input { width: 100%; background: var(--bg); border: 1px solid var(--border); color: var(--text); border-radius: 10px; padding: 10px 14px; font-size: 14px; outline: none; margin-bottom: 14px; }
.modal-input:focus { border-color: var(--accent); }
.modal-actions { display: flex; gap: 10px; justify-content: flex-end; }

/* ── AUTH ── */
.auth-wrap { min-height: 100vh; display: flex; align-items: center; justify-content: center; flex-direction: column; gap: 20px; }
.auth-card { background: var(--surface); border: 1px solid var(--border); border-radius: 20px; padding: 40px; width: 360px; }
.auth-logo { text-align: center; font-size: 22px; font-weight: 700; margin-bottom: 28px; }
.auth-input { width: 100%; background: var(--bg); border: 1px solid var(--border); color: var(--text); border-radius: 10px; padding: 12px 16px; font-size: 14px; outline: none; margin-bottom: 12px; display: block; }
.auth-input:focus { border-color: var(--accent); }
.auth-btn { width: 100%; background: var(--accent); border: none; color: #fff; border-radius: 10px; padding: 13px; font-size: 15px; font-weight: 600; cursor: pointer; margin-top: 4px; }
.auth-btn:hover { opacity: .88; }
.auth-link { text-align: center; margin-top: 16px; font-size: 13px; color: var(--muted); }
.auth-link a { color: var(--accent); text-decoration: none; }
.flash-msg { color: var(--danger); font-size: 13px; margin-bottom: 10px; text-align: center; }
.credit { font-size: 12px; color: #444; text-align: center; }
.credit span { color: var(--accent); letter-spacing: 2px; }

/* ── ADMIN ── */
.admin-wrap { padding: 30px 36px; }
.admin-table { width: 100%; border-collapse: collapse; }
.admin-table th { text-align: left; font-size: 12px; color: var(--muted); padding: 10px 12px; border-bottom: 1px solid var(--border); }
.admin-table td { padding: 13px 12px; border-bottom: 1px solid rgba(255,255,255,.04); font-size: 14px; }
.admin-table tr:hover td { background: var(--surface); }
.badge { font-size: 11px; padding: 3px 9px; border-radius: 20px; }
.badge.blocked { background: rgba(226,75,74,.15); color: var(--danger); }
.badge.active  { background: rgba(93,202,165,.12); color: var(--accent2); }

/* ── SHARE TOAST ── */
#share-toast { display: none; position: fixed; bottom: 28px; left: 50%; transform: translateX(-50%); background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 12px 20px; font-size: 13px; z-index: 9999; min-width: 300px; }
#share-toast input { background: var(--bg); border: 1px solid var(--border); color: var(--text); border-radius: 8px; padding: 7px 10px; font-size: 12px; width: 100%; margin-top: 8px; outline: none; }

/* ── EMPTY STATE ── */
.empty { text-align: center; padding: 60px 20px; color: var(--muted); }
.empty-icon { font-size: 48px; margin-bottom: 14px; }
.empty p { font-size: 14px; }

/* ── FOOTER ── */
.footer { text-align: center; padding: 24px; color: #333; font-size: 13px; border-top: 1px solid var(--border); }
.footer b { color: var(--accent); }
"""

# ─── HTML SHABLONLARI ─────────────────────────────────────────────────────────

def base_page(content, title="Virtual Album"):
    return f"""<!DOCTYPE html><html lang='uz'><head><meta charset='UTF-8'>
<meta name='viewport' content='width=device-width, initial-scale=1'>
<title>{title}</title><style>{CSS}</style></head><body>{content}</body></html>"""

# ─── YO'NALISHLAR ─────────────────────────────────────────────────────────────

@app.route('/')
def index(): return redirect(url_for('dashboard'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()
        if user and check_password_hash(user.password, request.form['password']):
            if user.is_blocked:
                flash("Siz admin tomonidan bloklangansiz!")
                return redirect(url_for('login'))
            session.update({'user_id': user.id, 'username': user.username, 'is_admin': user.is_admin})
            return redirect(url_for('dashboard'))
        flash("Login yoki parol xato!")

    msgs = [f"<p class='flash-msg'>{m}</p>" for m in (request.args.get('flash', ''),) if m]
    flash_html = ''.join(msgs)
    content = f"""
    <div class='auth-wrap'>
      <div class='auth-card'>
        <div class='auth-logo'><span style='color:var(--accent)'>●</span> Virtual Album</div>
        {"{% with messages = get_flashed_messages() %}{% if messages %}<p class='flash-msg'>{{ messages[0] }}</p>{% endif %}{% endwith %}"}
        <form method='POST'>
          <input class='auth-input' name='username' placeholder='Login' required>
          <input class='auth-input' type='password' name='password' placeholder='Parol' required>
          <button class='auth-btn' type='submit'>Kirish</button>
        </form>
        <div class='auth-link'><a href='/register'>Ro'yxatdan o'tish →</a></div>
      </div>
      <div class='credit'>Dasturchi: <span>S U H R O B</span> · Virtual Cloud Servis © 2026</div>
    </div>"""
    return render_template_string(base_page(content, "Kirish"))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        u, p = request.form['username'], request.form['password']
        if User.query.filter_by(username=u).first():
            flash("Bu login band!")
        else:
            db.session.add(User(username=u, password=generate_password_hash(p)))
            db.session.commit()
            os.makedirs(os.path.join(BASE_DIR, u), exist_ok=True)
            return redirect(url_for('login'))
    content = f"""
    <div class='auth-wrap'>
      <div class='auth-card'>
        <div class='auth-logo'><span style='color:var(--accent)'>●</span> Ro'yxatdan o'tish</div>
        {"{% with messages = get_flashed_messages() %}{% if messages %}<p class='flash-msg'>{{ messages[0] }}</p>{% endif %}{% endwith %}"}
        <form method='POST'>
          <input class='auth-input' name='username' placeholder='Yangi login' required>
          <input class='auth-input' type='password' name='password' placeholder='Yangi parol' required>
          <button class='auth-btn' type='submit'>Ro'yxatdan o'tish</button>
        </form>
        <div class='auth-link'><a href='/login'>← Orqaga</a></div>
      </div>
      <div class='credit'>Dasturchi: <span>S U H R O B</span> · Virtual Cloud Servis © 2026</div>
    </div>"""
    return render_template_string(base_page(content, "Ro'yxat"))

@app.route('/dashboard')
@login_required
def dashboard():
    u    = User.query.get(session['user_id'])
    u_dir= os.path.join(BASE_DIR, u.username)
    os.makedirs(u_dir, exist_ok=True)

    current_size  = get_dir_size(u_dir)
    limit_bytes   = u.storage_limit_gb * 1024**3
    pct           = min(int(current_size / limit_bytes * 100), 100) if limit_bytes else 0
    all_files     = os.listdir(u_dir)
    images        = [f for f in all_files if file_type(f) == 'image']
    albums        = Album.query.filter_by(user_id=u.id).all()

    # Fayl → albom mapping
    fa_map = {}
    for fa in FileAlbum.query.filter_by(user_id=u.id).all():
        fa_map[fa.filename] = fa.album_id

    # Filtrlar
    q          = request.args.get('q', '').lower()
    ftype      = request.args.get('type', '')
    album_id   = request.args.get('album', '')

    files_data = []
    for fname in all_files:
        ft = file_type(fname)
        if q and q not in fname.lower(): continue
        if ftype and ft != ftype: continue
        if album_id:
            if album_id == 'none':
                if fname in fa_map: continue
            else:
                if str(fa_map.get(fname)) != album_id: continue
        fpath = os.path.join(u_dir, fname)
        files_data.append({
            'name': fname,
            'size': format_size(os.path.getsize(fpath)),
            'type': ft,
            'album_id': fa_map.get(fname),
        })

    # Albom chip lari
    album_chips = "<a href='/dashboard' class='album-chip" + (" active" if not album_id else "") + "'>Hammasi</a>"
    for alb in albums:
        cnt = sum(1 for fa in FileAlbum.query.filter_by(user_id=u.id, album_id=alb.id).all())
        active = ' active' if album_id == str(alb.id) else ''
        album_chips += f"<a href='/dashboard?album={alb.id}' class='album-chip{active}'>{alb.name} <span class='chip-count'>{cnt}</span></a>"
    album_chips += "<a href='/dashboard?album=none' class='album-chip" + (" active" if album_id == 'none' else "") + "'>Albumsiz</a>"

    # Fayl kartochkalari
    ICONS = {'video':'🎬','audio':'🎵','pdf':'📄','archive':'📦','office':'📊','file':'📁'}
    THUMB_CLASS = {'video':'thumb-video','audio':'thumb-audio','pdf':'thumb-pdf','archive':'thumb-archive','office':'thumb-office','file':''}
    cards_html = ""
    for f in files_data:
        fn, ft2, fsz, falb = f['name'], f['type'], f['size'], f['album_id']
        if ft2 == 'image':
            thumb = f"<img src='/view/{fn}' loading='lazy'>"
        else:
            icon = ICONS.get(ft2, '📁')
            tc   = THUMB_CLASS.get(ft2, '')
            thumb = f"<div class='ft-icon'>{icon}</div>"
            thumb = f"<div class='{tc}'>" + thumb + "</div>"

        lb_attr = f"onclick=\"openLB('/view/{fn}','{fn}','{ft2}')\"" if ft2 in ('image','video') else ""
        alb_opts = "".join(f"<option value='{a.id}' {'selected' if falb==a.id else ''}>{a.name}</option>" for a in albums)
        alb_select = f"<select class='file-btn' onchange=\"moveAlbum('{fn}',this.value)\" style='max-width:100px'><option value=''>Albom...</option>{alb_opts}</select>" if albums else ""

        cards_html += f"""
        <div class='file-card'>
          <div class='file-thumb' {lb_attr}>{thumb}</div>
          <div class='file-info'>
            <div class='file-name' title='{fn}'>{fn[:20]}</div>
            <div class='file-meta'>{fsz} · {ft2}</div>
            <div class='file-actions'>
              <a href='/download/{fn}' class='file-btn'>⬇</a>
              <a href='#' class='file-btn' onclick="shareFile('{fn}');return false;">🔗</a>
              {alb_select}
              <a href='/delete/{fn}' class='file-btn del' onclick="return confirm('O\\'chirish?')">🗑</a>
            </div>
          </div>
        </div>"""

    if not files_data:
        cards_html = "<div class='empty' style='grid-column:1/-1'><div class='empty-icon'>☁️</div><p>Hech qanday fayl topilmadi</p></div>"

    admin_link = "<a href='/admin' class='nav-link'>Admin panel</a>" if session.get('is_admin') else ""
    initials   = u.username[:2].upper()

    content = f"""
    <nav class='nav'>
      <div class='nav-logo'><div class='logo-dot'></div> Virtual Album</div>
      <div class='nav-right'>
        {admin_link}
        <div class='avatar'>{initials}</div>
        <span style='font-size:14px;color:var(--muted)'>@{u.username}</span>
        <a href='/logout' class='nav-link danger'>Chiqish</a>
      </div>
    </nav>

    <div class='search-wrap'>
      <form method='GET' action='/dashboard'>
        <div class='search-row'>
          <input class='search-input' name='q' placeholder='🔍  Fayl qidirish...' value='{q}'>
          <select class='filter-select' name='type' onchange='this.form.submit()'>
            <option value=''>Barcha turlar</option>
            <option value='image' {'selected' if ftype=='image' else ''}>🖼 Rasm</option>
            <option value='video' {'selected' if ftype=='video' else ''}>🎬 Video</option>
            <option value='audio' {'selected' if ftype=='audio' else ''}>🎵 Audio</option>
            <option value='pdf'   {'selected' if ftype=='pdf'   else ''}>📄 PDF</option>
            <option value='archive' {'selected' if ftype=='archive' else ''}>📦 Arxiv</option>
            <option value='file' {'selected' if ftype=='file' else ''}>📁 Boshqa</option>
          </select>
          <button type='submit' class='btn'>Qidirish</button>
        </div>
      </form>
    </div>

    <div class='stats'>
      <div class='stat-card'>
        <div class='stat-label'>Jami fayllar</div>
        <div class='stat-val'>{len(all_files)}</div>
        <div class='stat-sub'>{len(images)} ta rasm</div>
      </div>
      <div class='stat-card'>
        <div class='stat-label'>Xotira</div>
        <div class='stat-val'>{format_size(current_size)}</div>
        <div class='progress-track'><div class='progress-fill' style='width:{pct}%'></div></div>
        <div class='stat-sub'>{u.storage_limit_gb} GB limitdan · {pct}%</div>
      </div>
      <div class='stat-card'>
        <div class='stat-label'>Albumlar</div>
        <div class='stat-val'>{len(albums)}</div>
        <div class='stat-sub'>fayl guruhlari</div>
      </div>
    </div>

    <div class='actions'>
      <button class='btn primary' onclick='document.getElementById("f-in").click()'>⬆ Fayl yuklash</button>
      <button class='btn' onclick='document.getElementById("album-modal").classList.add("open")'>📂 Albom yaratish</button>
    </div>

    <input type='file' id='f-in' style='display:none' multiple onchange='uploadFiles()'>

    <div id='upload-progress'>
      <div id='up-track'><div id='up-fill'></div></div>
      <div id='up-label'>Yuklanmoqda...</div>
    </div>

    <div class='section-title'>Albumlar</div>
    <div class='albums-row'>{album_chips}</div>

    <div class='section-title'>Fayllar ({len(files_data)} ta)</div>
    <div class='file-grid'>{cards_html}</div>

    <div class='footer'>Dasturchi: <b>S U H R O B</b> · Virtual Album Cloud System © 2026</div>

    <!-- LIGHTBOX -->
    <div id='lb'>
      <span id='lb-close' onclick='closeLB()'>✕</span>
      <div id='lb-content'></div>
      <div id='lb-name'></div>
    </div>

    <!-- ALBUM MODAL -->
    <div id='album-modal'>
      <div class='modal-card'>
        <div class='modal-title'>Yangi albom</div>
        <form method='POST' action='/album/create'>
          <input class='modal-input' name='name' placeholder='Albom nomi' required>
          <div class='modal-actions'>
            <button type='button' class='btn' onclick='document.getElementById("album-modal").classList.remove("open")'>Bekor</button>
            <button type='submit' class='btn primary'>Yaratish</button>
          </div>
        </form>
      </div>
    </div>

    <!-- SHARE TOAST -->
    <div id='share-toast'>
      <div style='font-size:13px;font-weight:500'>🔗 Havola tayyor — 24 soat amal qiladi</div>
      <input id='share-url' readonly onclick='this.select()'>
      <div style='margin-top:8px;display:flex;gap:8px'>
        <button class='btn' style='flex:1' onclick='copyShare()'>Nusxa olish</button>
        <button class='btn' onclick='document.getElementById("share-toast").style.display="none"'>✕</button>
      </div>
    </div>

    <script>
    function uploadFiles() {{
      const files = document.getElementById('f-in').files;
      if (!files.length) return;
      const fd = new FormData();
      for (let f of files) fd.append('file', f);
      const prog = document.getElementById('upload-progress');
      const fill = document.getElementById('up-fill');
      const label= document.getElementById('up-label');
      prog.style.display = 'block';
      const xhr = new XMLHttpRequest();
      xhr.open('POST', '/upload', true);
      xhr.upload.onprogress = e => {{
        if (e.lengthComputable) {{
          const p = Math.round(e.loaded/e.total*100);
          fill.style.width = p + '%';
          label.textContent = p + '% yuklanmoqda...';
        }}
      }};
      xhr.onload = () => {{
        const res = JSON.parse(xhr.responseText);
        if (res.error) {{ alert(res.error); }}
        location.reload();
      }};
      xhr.send(fd);
    }}

    function openLB(url, name, type) {{
      const lb = document.getElementById('lb');
      const c  = document.getElementById('lb-content');
      document.getElementById('lb-name').textContent = name;
      if (type === 'video') {{
        c.innerHTML = `<video src="${{url}}" controls autoplay style="max-width:90vw;max-height:80vh;border-radius:10px"></video>`;
      }} else {{
        c.innerHTML = `<img src="${{url}}" alt="${{name}}">`;
      }}
      lb.classList.add('open');
    }}
    function closeLB() {{
      document.getElementById('lb').classList.remove('open');
      document.getElementById('lb-content').innerHTML = '';
    }}
    document.getElementById('lb').addEventListener('click', e => {{ if(e.target===document.getElementById('lb')) closeLB(); }});

    function shareFile(fname) {{
      fetch('/share/' + encodeURIComponent(fname), {{method:'POST'}})
        .then(r=>r.json())
        .then(d=>{{
          const toast = document.getElementById('share-toast');
          document.getElementById('share-url').value = d.url;
          toast.style.display = 'block';
        }});
    }}
    function copyShare() {{
      const inp = document.getElementById('share-url');
      inp.select(); document.execCommand('copy');
      setTimeout(()=>document.getElementById('share-toast').style.display='none', 2000);
    }}

    function moveAlbum(fname, albumId) {{
      fetch('/file/album', {{
        method: 'POST',
        headers: {{'Content-Type':'application/json'}},
        body: JSON.stringify({{filename: fname, album_id: albumId || null}})
      }}).then(()=>location.reload());
    }}
    </script>
    """
    return render_template_string(base_page(content, "Dashboard"), **{})

# ─── UPLOAD ───────────────────────────────────────────────────────────────────

@app.route('/upload', methods=['POST'])
@login_required
def upload():
    u     = User.query.get(session['user_id'])
    u_dir = os.path.join(BASE_DIR, u.username)
    limit = u.storage_limit_gb * 1024**3
    for f in request.files.getlist('file'):
        if get_dir_size(u_dir) + (request.content_length or 0) > limit:
            return jsonify(error=f"{u.storage_limit_gb} GB limit to'lgan!")
        f.save(os.path.join(u_dir, secure_filename(f.filename)))
    return jsonify(success=True)

# ─── DOWNLOAD ─────────────────────────────────────────────────────────────────

@app.route('/download/<name>')
@login_required
def download(name):
    return send_from_directory(os.path.join(BASE_DIR, session['username']), name, as_attachment=True)

# ─── VIEW ─────────────────────────────────────────────────────────────────────

@app.route('/view/<name>')
@login_required
def view(name):
    return send_from_directory(os.path.join(BASE_DIR, session['username']), name)

# ─── DELETE ───────────────────────────────────────────────────────────────────

@app.route('/delete/<name>')
@login_required
def delete_file(name):
    try: os.remove(os.path.join(BASE_DIR, session['username'], name))
    except: pass
    FileAlbum.query.filter_by(user_id=session['user_id'], filename=name).delete()
    db.session.commit()
    return redirect(url_for('dashboard'))

# ─── ALBUMS ───────────────────────────────────────────────────────────────────

@app.route('/album/create', methods=['POST'])
@login_required
def create_album():
    name = request.form.get('name', '').strip()
    if name:
        db.session.add(Album(user_id=session['user_id'], name=name))
        db.session.commit()
    return redirect(url_for('dashboard'))

@app.route('/file/album', methods=['POST'])
@login_required
def set_file_album():
    data     = request.get_json()
    filename = data.get('filename')
    album_id = data.get('album_id')
    fa = FileAlbum.query.filter_by(user_id=session['user_id'], filename=filename).first()
    if album_id:
        if fa: fa.album_id = int(album_id)
        else:  db.session.add(FileAlbum(user_id=session['user_id'], filename=filename, album_id=int(album_id)))
    else:
        if fa: db.session.delete(fa)
    db.session.commit()
    return jsonify(ok=True)

# ─── SHARE LINKS ──────────────────────────────────────────────────────────────

@app.route('/share/<name>', methods=['POST'])
@login_required
def create_share(name):
    token = uuid.uuid4().hex
    expires = time.time() + 86400  # 24 soat
    db.session.add(ShareLink(token=token, user_id=session['user_id'], filename=name, expires_at=expires))
    db.session.commit()
    url = request.host_url + f"shared/{token}"
    return jsonify(url=url)

@app.route('/shared/<token>')
def shared_file(token):
    link = ShareLink.query.filter_by(token=token).first()
    if not link or time.time() > link.expires_at:
        return "<h2 style='font-family:sans-serif;padding:40px;'>Havola muddati tugagan yoki mavjud emas.</h2>", 404
    user = User.query.get(link.user_id)
    return send_from_directory(os.path.join(BASE_DIR, user.username), link.filename)

# ─── ADMIN ────────────────────────────────────────────────────────────────────

@app.route('/admin')
@login_required
@admin_only
def admin_panel():
    users = User.query.all()
    rows = ""
    for u in users:
        sz = format_size(get_dir_size(os.path.join(BASE_DIR, u.username)))
        badge = "<span class='badge blocked'>Bloklangan</span>" if u.is_blocked else "<span class='badge active'>Faol</span>"
        actions = ""
        if u.username != session['username']:
            actions = f"<a href='/admin/toggle/{u.id}' class='btn'>{'Ochish' if u.is_blocked else 'Bloklash'}</a> <a href='/admin/del/{u.id}' class='btn danger' onclick=\"return confirm('O\\'chirish?')\">O'chirish</a>"
        limit_form = f"<form action='/admin/limit/{u.id}' method='POST' style='display:flex;gap:6px;align-items:center'><input type='number' name='new_limit' value='{u.storage_limit_gb}' style='width:60px;background:var(--bg);border:1px solid var(--border);color:var(--text);border-radius:8px;padding:5px 8px;font-size:13px'><button class='btn' style='padding:5px 10px'>OK</button></form>"
        rows += f"<tr><td>{u.username}</td><td>{badge}</td><td>{sz} / {u.storage_limit_gb} GB</td><td>{limit_form}</td><td>{actions}</td></tr>"

    content = f"""
    <nav class='nav'>
      <div class='nav-logo'><div class='logo-dot'></div> Admin Panel</div>
      <div class='nav-right'><a href='/dashboard' class='nav-link'>← Dashboard</a></div>
    </nav>
    <div class='admin-wrap'>
      <table class='admin-table'>
        <tr><th>Foydalanuvchi</th><th>Holat</th><th>Xotira</th><th>Limit</th><th>Amallar</th></tr>
        {rows}
      </table>
    </div>
    <div class='footer'>Tizim boshqaruvchisi: <b>Suhrob</b></div>"""
    return render_template_string(base_page(content, "Admin"))

@app.route('/admin/limit/<int:uid>', methods=['POST'])
@login_required
@admin_only
def change_limit(uid):
    u = User.query.get(uid)
    if u:
        u.storage_limit_gb = int(request.form.get('new_limit', 10))
        db.session.commit()
    return redirect(url_for('admin_panel'))

@app.route('/admin/toggle/<int:uid>')
@login_required
@admin_only
def toggle_user(uid):
    u = User.query.get(uid)
    if u and u.username != session['username']:
        u.is_blocked = not u.is_blocked
        db.session.commit()
    return redirect(url_for('admin_panel'))

@app.route('/admin/del/<int:uid>')
@login_required
@admin_only
def admin_delete_user(uid):
    u = User.query.get(uid)
    if u and u.username != session['username']:
        db.session.delete(u); db.session.commit()
    return redirect(url_for('admin_panel'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ─── START ────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username='suhrob').first():
            db.session.add(User(username='suhrob', password=generate_password_hash('6800'), is_admin=True, storage_limit_gb=100))
            db.session.commit()
            os.makedirs(os.path.join(BASE_DIR, 'suhrob'), exist_ok=True)
    app.run(host='0.0.0.0', port=5000, debug=True)
