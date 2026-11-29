import sqlite3, time, json
from .config import DB_PATH

def connect():
    db=sqlite3.connect(DB_PATH, timeout=30)
    db.execute('PRAGMA busy_timeout=30000'); db.execute('PRAGMA foreign_keys=ON'); db.execute('PRAGMA journal_mode=WAL')
    db.row_factory=sqlite3.Row
    return db

def _cols(db, table): return {r[1] for r in db.execute(f'PRAGMA table_info({table})')}

def init_db():
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,username TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,created INTEGER NOT NULL,role TEXT NOT NULL DEFAULT 'user',avatar TEXT DEFAULT '',display_name TEXT DEFAULT '',last_login INTEGER DEFAULT 0,active INTEGER NOT NULL DEFAULT 1)''')
        db.execute('''CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,url TEXT NOT NULL,mode TEXT NOT NULL,quality TEXT NOT NULL,status TEXT NOT NULL,progress REAL DEFAULT 0,title TEXT DEFAULT '',filename TEXT DEFAULT '',error TEXT DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL,speed REAL DEFAULT 0,eta INTEGER DEFAULT 0,user_id INTEGER REFERENCES users(id),channel TEXT DEFAULT '',thumbnail TEXT DEFAULT '',duration INTEGER DEFAULT 0,fps REAL DEFAULT 0,resolution INTEGER DEFAULT 0,size_bytes INTEGER DEFAULT 0,attempt INTEGER DEFAULT 0,max_attempts INTEGER DEFAULT 5,started REAL DEFAULT 0,finished REAL DEFAULT 0,preset TEXT DEFAULT '',requested_fps TEXT DEFAULT 'best',provider TEXT DEFAULT '',codec TEXT DEFAULT '',mime TEXT DEFAULT '')''')
        db.execute('CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        db.execute('''CREATE TABLE IF NOT EXISTS user_settings(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,key TEXT NOT NULL,value TEXT NOT NULL,PRIMARY KEY(user_id,key))''')
        db.execute('''CREATE TABLE IF NOT EXISTS presets(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,name TEXT NOT NULL,mode TEXT NOT NULL,quality TEXT NOT NULL,fps TEXT DEFAULT 'best',created INTEGER NOT NULL)''')
        existing=_cols(db,'tasks')
        additions={'user_id':'INTEGER REFERENCES users(id)','speed':'REAL DEFAULT 0','eta':'INTEGER DEFAULT 0','channel':"TEXT DEFAULT ''",'thumbnail':"TEXT DEFAULT ''",'duration':'INTEGER DEFAULT 0','fps':'REAL DEFAULT 0','resolution':'INTEGER DEFAULT 0','size_bytes':'INTEGER DEFAULT 0','attempt':'INTEGER DEFAULT 0','max_attempts':'INTEGER DEFAULT 5','started':'REAL DEFAULT 0','finished':'REAL DEFAULT 0','preset':"TEXT DEFAULT ''",'requested_fps':"TEXT DEFAULT 'best'",'provider':"TEXT DEFAULT ''",'codec':"TEXT DEFAULT ''",'mime':"TEXT DEFAULT ''"}
        for c,t in additions.items():
            if c not in existing: db.execute(f'ALTER TABLE tasks ADD COLUMN {c} {t}')
        for sql in ['CREATE INDEX IF NOT EXISTS idx_tasks_user_created ON tasks(user_id,created DESC)','CREATE INDEX IF NOT EXISTS idx_tasks_user_status ON tasks(user_id,status)','CREATE INDEX IF NOT EXISTS idx_tasks_user_updated ON tasks(user_id,updated DESC)']: db.execute(sql)
        defaults={'default_mode':'video','default_quality':'best','default_fps':'best','queue_limit':'20','max_attempts':'5','theme':'midnight'}
        for k,v in defaults.items(): db.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',(k,v))
        # Backfill requested_fps from old rows without touching user-owned data.
        db.execute("UPDATE tasks SET requested_fps='best' WHERE requested_fps IS NULL OR requested_fps=''")
        if db.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]==0:
            r=db.execute('SELECT id FROM users ORDER BY id LIMIT 1').fetchone()
            if r: db.execute('UPDATE users SET role="admin" WHERE id=?',(r[0],))

def create_task(task,user_id):
    now=time.time()
    with connect() as db:
        db.execute('''INSERT INTO tasks(id,url,mode,quality,status,created,updated,user_id,max_attempts,preset,requested_fps) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(task['id'],task['url'],task['mode'],task['quality'],'queued',now,now,user_id,task.get('max_attempts',5),task.get('preset',''),task.get('fps','best')))

def update_task(task_id,**fields):
    allowed={'status','progress','title','filename','error','speed','eta','channel','thumbnail','duration','fps','resolution','size_bytes','attempt','max_attempts','started','finished','preset','requested_fps','provider','codec','mime'}
    fields={k:v for k,v in fields.items() if k in allowed}
    if not fields:return
    fields['updated']=time.time()
    with connect() as db: db.execute('UPDATE tasks SET '+', '.join(f'{k}=?' for k in fields)+' WHERE id=?',(*fields.values(),task_id))

def list_tasks(user_id,limit=100):
    with connect() as db:return [dict(r) for r in db.execute('SELECT * FROM tasks WHERE user_id=? ORDER BY created DESC LIMIT ?',(user_id,limit)).fetchall()]

def get_task(task_id,user_id=None):
    with connect() as db:
        if user_id is None:r=db.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone()
        else:r=db.execute('SELECT * FROM tasks WHERE id=? AND user_id=?',(task_id,user_id)).fetchone()
        return dict(r) if r else None

def delete_task(task_id,user_id):
    with connect() as db:return db.execute('DELETE FROM tasks WHERE id=? AND user_id=?',(task_id,user_id)).rowcount>0

def clear_finished_tasks(user_id):
    with connect() as db:return db.execute("DELETE FROM tasks WHERE user_id=? AND status IN ('done','error','cancelled')",(user_id,)).rowcount

def list_settings(user_id):
    with connect() as db:
        x={r['key']:r['value'] for r in db.execute('SELECT * FROM settings')}; x.update({r['key']:r['value'] for r in db.execute('SELECT key,value FROM user_settings WHERE user_id=?',(user_id,))}); return x

def save_setting(user_id,key,value):
    with connect() as db:db.execute('INSERT INTO user_settings(user_id,key,value) VALUES(?,?,?) ON CONFLICT(user_id,key) DO UPDATE SET value=excluded.value',(user_id,key,value))

def pending_count(user_id):
    with connect() as db:return db.execute("SELECT COUNT(*) FROM tasks WHERE user_id=? AND status IN ('queued','running','cancelling','retrying')",(user_id,)).fetchone()[0]

def pending_count_total():
    with connect() as db:return db.execute("SELECT COUNT(*) FROM tasks WHERE status IN ('queued','running','cancelling','retrying')").fetchone()[0]

def duplicate_active_task(user_id,url,mode,quality,fps='best'):
    with connect() as db:
        r=db.execute("SELECT id FROM tasks WHERE user_id=? AND url=? AND mode=? AND quality=? AND requested_fps=? AND status IN ('queued','running','cancelling','retrying') LIMIT 1",(user_id,url,mode,quality,str(fps))).fetchone(); return r[0] if r else None

def user(user_id):
    with connect() as db:
        r=db.execute('SELECT id,username,role,avatar,display_name,created,last_login,active FROM users WHERE id=?',(user_id,)).fetchone(); return dict(r) if r else None

def set_user_profile(user_id,display_name=None,avatar=None):
    f=[];v=[]
    if display_name is not None:f.append('display_name=?');v.append(display_name[:60])
    if avatar is not None:f.append('avatar=?');v.append(avatar[:500])
    if f:
        v.append(user_id)
        with connect() as db:db.execute('UPDATE users SET '+','.join(f)+' WHERE id=?',v)

def touch_login(user_id):
    with connect() as db:db.execute('UPDATE users SET last_login=?,active=1 WHERE id=?',(int(time.time()),user_id))

def all_users():
    with connect() as db:return [dict(r) for r in db.execute('SELECT id,username,role,avatar,display_name,created,last_login,active FROM users ORDER BY id').fetchall()]

def set_user_role(user_id,role):
    with connect() as db:db.execute('UPDATE users SET role=? WHERE id=?',(role,user_id))

def set_user_active(user_id,active):
    with connect() as db:db.execute('UPDATE users SET active=? WHERE id=?',(1 if active else 0,user_id))

def presets(user_id):
    with connect() as db:return [dict(r) for r in db.execute('SELECT id,name,mode,quality,fps,created FROM presets WHERE user_id=? OR user_id IS NULL ORDER BY user_id IS NOT NULL DESC,created DESC',(user_id,)).fetchall()]

def create_preset(user_id,name,mode,quality,fps='best'):
    with connect() as db:return db.execute('INSERT INTO presets(user_id,name,mode,quality,fps,created) VALUES(?,?,?,?,?,?)',(user_id,name[:40],mode,quality,fps,int(time.time()))).lastrowid

def delete_preset(user_id,preset_id):
    with connect() as db:return db.execute('DELETE FROM presets WHERE id=? AND user_id=?',(preset_id,user_id)).rowcount>0

def stats(user_id):
    with connect() as db:
        q=lambda s:db.execute(s,(user_id,)).fetchone()[0]
        return {'total':q('SELECT COUNT(*) FROM tasks WHERE user_id=?'),'done':q("SELECT COUNT(*) FROM tasks WHERE user_id=? AND status='done'"),'failed':q("SELECT COUNT(*) FROM tasks WHERE user_id=? AND status='error'"),'active':q("SELECT COUNT(*) FROM tasks WHERE user_id=? AND status IN ('queued','running','retrying','cancelling')"),'bytes':int(q("SELECT COALESCE(SUM(size_bytes),0) FROM tasks WHERE user_id=? AND status='done'") or 0),'download_time':round(float(q("SELECT COALESCE(SUM(CASE WHEN finished>started THEN finished-started ELSE 0 END),0) FROM tasks WHERE user_id=? AND status='done'") or 0),1)}

def analytics(user_id,months=6):
    start=time.time()-months*31*86400
    with connect() as db:
        monthly=db.execute("SELECT strftime('%Y-%m',datetime(created,'unixepoch','localtime')) month,COUNT(*) count,COALESCE(SUM(size_bytes),0) bytes FROM tasks WHERE user_id=? AND created>=? GROUP BY month ORDER BY month",(user_id,start)).fetchall()
        quality=db.execute("SELECT quality,COUNT(*) count FROM tasks WHERE user_id=? AND status='done' GROUP BY quality ORDER BY count DESC LIMIT 1",(user_id,)).fetchone()
        avg=db.execute("SELECT COALESCE(AVG(size_bytes),0) FROM tasks WHERE user_id=? AND status='done' AND size_bytes>0",(user_id,)).fetchone()[0]
        modes=db.execute("SELECT mode,COUNT(*) count FROM tasks WHERE user_id=? AND status='done' GROUP BY mode",(user_id,)).fetchall()
    return {'monthly':[dict(r) for r in monthly],'most_used_quality':dict(quality) if quality else None,'avg_size':int(avg or 0),'by_mode':[dict(r) for r in modes]}
