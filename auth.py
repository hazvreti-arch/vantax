import re, sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from .database import connect, touch_login
USER_RE=re.compile(r'^[a-zA-Z0-9_.-]{3,24}$')
def create_user(username,password):
    username=(username or '').strip()
    if not USER_RE.fullmatch(username): raise ValueError('Kullanıcı adı 3-24 karakter olmalı; harf, rakam, . _ - kullanılabilir.')
    if not isinstance(password,str) or len(password)<8 or len(password)>128: raise ValueError('Şifre 8-128 karakter arasında olmalı.')
    try:
        with connect() as db:
            cur=db.execute('INSERT INTO users(username,password_hash,created) VALUES(?,?,strftime("%s","now"))',(username.lower(),generate_password_hash(password)))
            user={'id':cur.lastrowid,'username':username.lower(),'role':'user'}
            if cur.lastrowid==1: db.execute("UPDATE users SET role='admin' WHERE id=?",(cur.lastrowid,)); user['role']='admin'
            return user
    except sqlite3.IntegrityError: raise ValueError('Bu kullanıcı adı zaten kullanılıyor.')
def authenticate(username,password):
    with connect() as db: row=db.execute('SELECT id,username,password_hash,role,active FROM users WHERE username=?',((username or '').strip().lower(),)).fetchone()
    if row and row['active'] and check_password_hash(row['password_hash'],password or ''):
        touch_login(row['id']); return {'id':row['id'],'username':row['username'],'role':row['role']}
    return None
