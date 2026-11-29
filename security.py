from urllib.parse import urlparse
import re, ipaddress

def validate_url(url):
    if not isinstance(url,str): raise ValueError('Geçerli bir video bağlantısı gir.')
    url=url.strip()
    if not url or len(url)>2048 or any(ch.isspace() for ch in url): raise ValueError('Bağlantı boş, çok uzun veya hatalı biçimde.')
    try: parsed=urlparse(url); host=parsed.hostname; _=parsed.port
    except ValueError: raise ValueError('Bağlantı biçimi geçersiz.')
    if parsed.scheme.lower() not in ('http','https') or not host: raise ValueError('Yalnızca http veya https ile başlayan geçerli bağlantılar kabul edilir.')
    if parsed.username or parsed.password: raise ValueError('Kullanıcı bilgisi içeren bağlantılar kabul edilmiyor.')
    host=host.rstrip('.').lower()
    if host=='localhost' or host.endswith('.local'): raise ValueError('Yerel ağ adresleri kabul edilmiyor.')
    try:
        ip=ipaddress.ip_address(host)
        if not ip.is_global: raise ValueError('Genel internet adresi gir.')
    except ValueError as exc:
        if str(exc)=='Genel internet adresi gir.': raise
        if not re.fullmatch(r'(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(\.([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?))*',host): raise ValueError('Bağlantı adresi geçersiz görünüyor.')
    if '.' not in host and host!='localhost': raise ValueError('Geçerli bir internet alan adı gir.')
    return url

def safe_filename(name):
    name=re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',str(name)); return name[:180].strip(' .') or 'media'
