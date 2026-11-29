from flask import Flask,render_template,request,jsonify,send_file,session,Response,stream_with_context,abort
from pathlib import Path
from datetime import timedelta
from functools import wraps
import secrets,time,threading,json,shutil,subprocess,re,os
from config import DOWNLOAD_DIR, PORT, HOST
from database import *
# Proje dosyalari GitHub deposunun kok dizininde bulunuyor.
# Eski core/ paket yapisina gecilirse fallback de desteklenir.
try:
    from tasks import manager
    from engine import inspect_url, dependencies, probe_media
    from auth import create_user, authenticate
except ModuleNotFoundError as exc:
    if exc.name not in {'tasks', 'engine', 'auth'}:
        raise
    from core.tasks import manager
    from core.engine import inspect_url, dependencies, probe_media
    from core.auth import create_user, authenticate

app=Flask(__name__)
secret_path=Path(__file__).resolve().parent/'data'/'session_secret';secret_path.parent.mkdir(parents=True,exist_ok=True)
if not secret_path.exists():secret_path.write_text(secrets.token_hex(32),encoding='ascii')
app.secret_key=secret_path.read_text(encoding='ascii').strip()
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',SESSION_COOKIE_SECURE=False,PERMANENT_SESSION_LIFETIME=timedelta(days=30),MAX_CONTENT_LENGTH=2*1024*1024)
init_db(); _rate={};_rate_lock=threading.Lock()

def current_user():return user(session.get('user_id')) if session.get('user_id') else None
def err(msg,status=400,**extra):return jsonify({'ok':False,'error':msg,**extra}),status
def valid_quality(value):
    value=str(value)
    return value=='best' or (value.isdigit() and 144 <= int(value) <= 8640)
def valid_fps(value):
    return str(value) in {'best','24','25','30','50','60','100','120','144','240'}
def csrf_ok():return bool(session.get('csrf') and request.headers.get('X-CSRF-Token')==session.get('csrf'))
def rate(bucket,limit=20,window=60):
    key=f'{bucket}:{request.remote_addr or "local"}';now=time.time()
    with _rate_lock:
        a=[x for x in _rate.get(key,[]) if now-x<window];a.append(now);_rate[key]=a;return len(a)<=limit
def login_required(f):
    @wraps(f)
    def w(*a,**k):
        if not session.get('user_id'):return err('Giriş gerekli.',401)
        u=current_user()
        if not u or not u['active']:session.clear();return err('Hesap pasif.',403)
        return f(*a,**k)
    return w
def admin_required(f):
    @wraps(f)
    def w(*a,**k):
        u=current_user()
        if not u:return err('Giriş gerekli.',401)
        if u['role']!='admin':return err('Yönetici yetkisi gerekli.',403)
        return f(*a,**k)
    return w
@app.before_request
def guard():
    if request.path.startswith(('/api/','/media')) and not session.get('user_id'):return err('Devam etmek için giriş yap.',401)
    if request.path.startswith('/api/') and request.method in ('POST','PUT','PATCH','DELETE') and not csrf_ok():return err('Güvenlik belirteci geçersiz. Sayfayı yenile.',403)
@app.after_request
def headers(r):
    r.headers['X-Content-Type-Options']='nosniff';r.headers['X-Frame-Options']='SAMEORIGIN';r.headers['Referrer-Policy']='same-origin';return r

@app.get('/')
def home():
    if not session.get('user_id'):return render_template('auth.html')
    u=current_user() or {};return render_template('index.html',username=u.get('username','VANTA'),role=u.get('role','user'),csrf=session.get('csrf',''))
@app.post('/auth/register')
def register():
    if not rate('register',8):return err('Çok fazla deneme.',429)
    d=request.get_json(silent=True) or request.form
    try:
        u=create_user(d.get('username',''),d.get('password',''));session.clear();session.permanent=True;session.update(user_id=u['id'],username=u['username'],role=u['role'],csrf=secrets.token_urlsafe(24));touch_login(u['id']);return jsonify(ok=True,user=u)
    except ValueError as e:return err(str(e))
@app.post('/auth/login')
def login():
    if not rate('login',12):return err('Çok fazla giriş denemesi.',429)
    d=request.get_json(silent=True) or request.form;u=authenticate(d.get('username',''),d.get('password',''))
    if not u:return err('Kullanıcı adı veya şifre hatalı.',401)
    if not u.get('active',1):return err('Bu hesap pasif.',403)
    touch_login(u['id']);session.clear();session.permanent=True;session.update(user_id=u['id'],username=u['username'],role=u['role'],csrf=secrets.token_urlsafe(24));return jsonify(ok=True,user=u,csrf=session['csrf'])
@app.post('/auth/logout')
def logout():session.clear();return jsonify(ok=True)

@app.get('/api/me')
@login_required
def me():return jsonify(user=current_user(),settings=list_settings(session['user_id']))
@app.patch('/api/me')
@login_required
def update_me():
    d=request.get_json(silent=True) or {};set_user_profile(session['user_id'],d.get('display_name'),d.get('avatar'));return jsonify(user=current_user())
@app.get('/api/health')
@login_required
def health():return jsonify(ok=True,app='VANTA ULTRA PRO MAX',version='17.0.0',dependencies=dependencies(),stats=stats(session['user_id']))
@app.get('/api/system')
@login_required
def system():
    root=(DOWNLOAD_DIR/str(session['user_id'])).resolve();root.mkdir(parents=True,exist_ok=True);du=shutil.disk_usage(root)
    return jsonify(dependencies=dependencies(),queue={'mine':pending_count(session['user_id']),'total':pending_count_total(),'workers':3},storage={'total':du.total,'free':du.free,'used':du.used})

@app.post('/api/inspect')
@login_required
def inspect_api():
    url=str((request.get_json(silent=True) or {}).get('url','')).strip()
    if not url:return err('Bir bağlantı gir.')
    try:return jsonify(inspect_url(url))
    except Exception as e:return err(str(e)[:700])
@app.post('/api/download')
@login_required
def download_api():
    d=request.get_json(silent=True) or {};url=str(d.get('url','')).strip();mode=d.get('mode','video');quality=str(d.get('quality','best'));fps=str(d.get('fps','best'));preset=str(d.get('preset','balanced')).lower();fallback=bool(d.get('allow_fallback',False))
    if mode not in ('video','audio') or not valid_quality(quality) or not valid_fps(fps) or preset not in ('fast','balanced','quality'):return err('Geçersiz format veya motor profili seçimi.')
    try:return jsonify(id=manager.submit(url,mode,quality,session['user_id'],fps,preset,fallback)),202
    except (ValueError,RuntimeError) as e:return err(str(e))
@app.post('/api/download/batch')
@login_required
def batch():
    d=request.get_json(silent=True) or {};raw=d.get('urls',[])
    if not isinstance(raw,list):return err('Bağlantılar liste biçiminde olmalı.')
    urls=list(dict.fromkeys(str(x).strip() for x in raw if str(x).strip()))
    if not 1<=len(urls)<=6:return err('1-6 farklı bağlantı gir.')
    mode=d.get('mode','video');quality=str(d.get('quality','best'));fps=str(d.get('fps','best'));preset=str(d.get('preset','balanced')).lower();fallback=bool(d.get('allow_fallback',False));ids=[]
    if mode not in ('video','audio') or not valid_quality(quality) or not valid_fps(fps) or preset not in ('fast','balanced','quality'):
        return err('Geçersiz format veya motor profili seçimi.')
    try:
        for u in urls:ids.append(manager.submit(u,mode,quality,session['user_id'],fps,preset,fallback))
        return jsonify(ids=ids,count=len(ids)),202
    except Exception as e:return err(str(e))

@app.get('/api/tasks')
@login_required
def tasks_api():return jsonify(tasks=list_tasks(session['user_id'],150),stats=stats(session['user_id']))
@app.get('/api/tasks/stream')
@login_required
def task_stream():
    uid=session['user_id']
    def gen():
        last='';start=time.time()
        while time.time()-start<300:
            rows=list_tasks(uid,150);payload=json.dumps({'tasks':rows,'stats':stats(uid)},ensure_ascii=False);sig=json.dumps([(r['id'],r['status'],r['progress'],r['speed'],r['eta'],r['filename']) for r in rows])
            if sig!=last:yield 'data: '+payload+'\n\n';last=sig
            else:yield ': keepalive\n\n'
            time.sleep(1)
    return Response(stream_with_context(gen()),mimetype='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})
@app.post('/api/tasks/<tid>/cancel')
@login_required
def cancel(tid):return jsonify(ok=True) if manager.cancel(tid,session['user_id']) else err('Görev bulunamadı.',404)
@app.post('/api/tasks/<tid>/retry')
@login_required
def retry(tid):
    t=get_task(tid,session['user_id'])
    if not t:return err('Görev bulunamadı.',404)
    if t['status'] not in ('error','cancelled'):return err('Bu görev yeniden denenemez.')
    try:return jsonify(id=manager.submit(t['url'],t['mode'],t['quality'],session['user_id'],t.get('requested_fps') or 'best',t.get('preset') or '')),202
    except Exception as e:return err(str(e))
@app.delete('/api/tasks/<tid>')
@login_required
def delete(tid):return jsonify(ok=True) if delete_task(tid,session['user_id']) else err('Görev bulunamadı.',404)
@app.post('/api/tasks/bulk')
@login_required
def bulk():
    d=request.get_json(silent=True) or {};ids=d.get('ids') or [];action=d.get('action');results=[]
    if len(ids)>50:return err('En fazla 50 görev.')
    for tid in ids:
        t=get_task(str(tid),session['user_id'])
        if not t:continue
        try:
            if action=='cancel':results.append({'id':tid,'ok':manager.cancel(str(tid),session['user_id'])})
            elif action=='delete' and t['status'] not in ('queued','running','retrying','cancelling'):results.append({'id':tid,'ok':delete_task(str(tid),session['user_id'])})
            elif action=='retry' and t['status'] in ('error','cancelled'):results.append({'id':tid,'new_id':manager.submit(t['url'],t['mode'],t['quality'],session['user_id'],t.get('requested_fps') or 'best',t.get('preset') or '')})
        except Exception as e:results.append({'id':tid,'ok':False,'error':str(e)[:200]})
    return jsonify(ok=True,results=results)
@app.post('/api/tasks/clear')
@login_required
def clear():return jsonify(ok=True,deleted=clear_finished_tasks(session['user_id']))

@app.get('/api/analytics')
@login_required
def analytics_api():return jsonify(stats=stats(session['user_id']),analytics=analytics(session['user_id'],12))
@app.get('/api/settings')
@login_required
def settings_api():return jsonify(list_settings(session['user_id']))
@app.put('/api/settings')
@login_required
def settings_update():
    d=request.get_json(silent=True) or {};allowed={'default_mode':('video','audio'),'default_quality':('best','4320','2160','1440','1080','720','576','540','480','360','240','144'),'default_fps':('best','240','144','120','100','60','50','30','25','24'),'theme':('midnight','oled','graphite'),'accent':('violet','cyan','blue','rose','amber'),'notifications':('on','off')}
    for k,v in d.items():
        if k not in allowed or v not in allowed[k]:return err('Geçersiz ayar.')
        save_setting(session['user_id'],k,v)
    return jsonify(settings=list_settings(session['user_id']))
@app.get('/api/presets')
@login_required
def preset_list():return jsonify(presets=presets(session['user_id']))
@app.post('/api/presets')
@login_required
def preset_create():
    d=request.get_json(silent=True) or {};name=str(d.get('name','')).strip();mode=d.get('mode','video');q=str(d.get('quality','best'));fps=str(d.get('fps','best'))
    if not name:return err('Preset adı gerekli.')
    if len(name)>40:return err('Preset adı en fazla 40 karakter olabilir.')
    if mode not in ('video','audio') or not valid_quality(q) or not valid_fps(fps):
        return err('Preset ayarları geçersiz.')
    return jsonify(id=create_preset(session['user_id'],name,mode,q,fps)),201
@app.delete('/api/presets/<int:pid>')
@login_required
def preset_delete(pid):return jsonify(ok=True) if delete_preset(session['user_id'],pid) else err('Preset bulunamadı.',404)

@app.get('/api/storage')
@login_required
def storage_api():
    root=(DOWNLOAD_DIR/str(session['user_id'])).resolve();root.mkdir(parents=True,exist_ok=True);du=shutil.disk_usage(root);files=[p for p in root.rglob('*') if p.is_file() and p.suffix.lower() not in ('.part','.temp','.source','.ytdl')]
    return jsonify(library_bytes=sum(p.stat().st_size for p in files),disk_total=du.total,disk_free=du.free,disk_used=du.used,count=len(files))

def media_root():root=(DOWNLOAD_DIR/str(session['user_id'])).resolve();root.mkdir(parents=True,exist_ok=True);return root
def safe_media(name):
    root=media_root();target=(root/name).resolve()
    if root!=target and root not in target.parents:abort(403)
    if not target.is_file() or target.suffix.lower() in ('.part','.temp','.source','.ytdl'):abort(404)
    return target
@app.get('/media/<path:name>')
@login_required
def media(name):return send_file(safe_media(name),as_attachment=False,conditional=True)
@app.get('/download/<path:name>')
@login_required
def device_download(name):return send_file(safe_media(name),as_attachment=True,download_name=safe_media(name).name,conditional=True)
@app.get('/api/media/<path:name>/probe')
@login_required
def media_probe(name):
    try:return jsonify(probe_media(safe_media(name)))
    except Exception as e:return err(str(e),422)

@app.post('/api/convert')
@login_required
def convert_media():
    d=request.get_json(silent=True) or {}; name=str(d.get('filename','')); outfmt=str(d.get('format','')).lower()
    if outfmt not in ('mp4','mp3','m4a','wav','webm'):
        return err('Desteklenmeyen çıktı formatı.')
    try:
        source=safe_media(name)
        if source.suffix.lower()=='.'+outfmt:
            return err('Dosya zaten bu formatta.')
        ffmpeg=shutil.which('ffmpeg')
        if not ffmpeg:return err('FFmpeg bulunamadı. Termux: pkg install ffmpeg -y',503)
        stem=re.sub(r'[^A-Za-z0-9._-]+','_',source.stem)[:100] or 'media'
        target=media_root()/f'{stem}_converted_{int(time.time())}.{outfmt}'
        if outfmt=='mp3': cmd=[ffmpeg,'-nostdin','-y','-i',str(source),'-vn','-c:a','libmp3lame','-b:a','192k',str(target)]
        elif outfmt=='m4a': cmd=[ffmpeg,'-nostdin','-y','-i',str(source),'-vn','-c:a','aac','-b:a','192k',str(target)]
        elif outfmt=='wav': cmd=[ffmpeg,'-nostdin','-y','-i',str(source),'-vn','-c:a','pcm_s16le',str(target)]
        elif outfmt=='webm': cmd=[ffmpeg,'-nostdin','-y','-i',str(source),'-c:v','libvpx-vp9','-c:a','libopus',str(target)]
        else: cmd=[ffmpeg,'-nostdin','-y','-i',str(source),'-c:v','libx264','-preset','veryfast','-crf','23','-c:a','aac','-movflags','+faststart',str(target)]
        proc=subprocess.run(cmd,capture_output=True,text=True,timeout=3600)
        if proc.returncode or not target.is_file() or target.stat().st_size==0:
            try: target.unlink(missing_ok=True)
            except Exception: pass
            return err('Dönüştürme başarısız: '+(proc.stderr or 'FFmpeg hata verdi')[-500:],422)
        return jsonify(ok=True,filename=target.name,size=target.stat().st_size,url='/download/'+target.name)
    except subprocess.TimeoutExpired:
        return err('Dönüştürme zaman aşımına uğradı.',408)
    except Exception as e:
        return err(str(e)[:500],422)

@app.get('/api/storage/files')
@login_required
def storage_files():
    root=media_root();items=[]
    for p in sorted(root.iterdir(),key=lambda x:x.stat().st_mtime if x.exists() else 0,reverse=True):
        if p.is_file() and p.suffix.lower() not in ('.part','.temp','.source','.ytdl'):
            try: items.append({'filename':p.name,'size':p.stat().st_size,'modified':int(p.stat().st_mtime),'ext':p.suffix.lower().lstrip('.')})
            except OSError: pass
    return jsonify(files=items,library_bytes=sum(x['size'] for x in items),count=len(items))

@app.delete('/api/storage/files/<path:name>')
@login_required
def delete_storage_file(name):
    try:
        target=safe_media(name)
        # Refuse to remove files belonging to active tasks.
        with connect() as db:
            active=db.execute("SELECT 1 FROM tasks WHERE user_id=? AND filename=? AND status IN ('queued','running','retrying','cancelling') LIMIT 1",(session['user_id'],target.name)).fetchone()
        if active:return err('Bu dosya aktif bir görev tarafından kullanılıyor.',409)
        target.unlink()
        return jsonify(ok=True)
    except Exception as e:return err(str(e)[:300],404)

@app.get('/manifest.webmanifest')
def manifest():
    return jsonify(name='VANTA ULTRA PRO MAX',short_name='VANTA',description='Kişisel medya indirme ve dönüştürme merkezi',start_url='/',display='standalone',background_color='#05060a',theme_color='#8e7cff',icons=[{'src':'/static/icons/vanta.svg','sizes':'any','type':'image/svg+xml','purpose':'any maskable'}])

@app.get('/service-worker.js')
def service_worker():
    from flask import send_from_directory
    r=send_from_directory(str(Path(__file__).resolve().parent/'static'),'service-worker.js',mimetype='application/javascript')
    r.headers['Service-Worker-Allowed']='/';r.headers['Cache-Control']='no-cache';return r

@app.get('/api/admin/overview')
@admin_required
def admin_overview():
    with connect() as db:
        pass
    return jsonify(users=all_users(),queue=pending_count_total(),dependencies=dependencies())
@app.patch('/api/admin/users/<int:uid>')
@admin_required
def admin_user(uid):
    d=request.get_json(silent=True) or {};target=user(uid)
    if not target:return err('Kullanıcı bulunamadı.',404)
    if 'role' in d and d['role'] in ('user','admin'):set_user_role(uid,d['role'])
    if 'active' in d:set_user_active(uid,bool(d['active']))
    return jsonify(user(user(uid)['id']))

if __name__=='__main__':
    print(f'VANTA ULTRA PRO MAX V17.0: http://{HOST}:{PORT}')
    app.run(host=HOST,port=PORT,debug=False,threaded=True)
