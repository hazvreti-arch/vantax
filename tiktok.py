import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import requests

from .security import safe_filename, validate_url

UA = 'Mozilla/5.0 (Linux; Android 16) AppleWebKit/537.36 Chrome/140 Mobile Safari/537.36'
TIMEOUT = 25


def _is_tiktok_host(host):
    host = (host or '').lower().rstrip('.')
    return host == 'tiktok.com' or host.endswith('.tiktok.com')


def _looks_like_tiktok(url):
    try:
        return _is_tiktok_host(urlparse(url).hostname)
    except Exception:
        return False


def _extract_universal(html):
    marker = '__UNIVERSAL_DATA_FOR_REHYDRATION__'
    m = re.search(r'<script[^>]+id=["\']' + re.escape(marker) + r'["\'][^>]*>(.*?)</script>', html, re.I | re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from _walk(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _walk(value)


def _find_item(data):
    for item in _walk(data or {}):
        if not isinstance(item, dict):
            continue
        if isinstance(item.get('itemStruct'), dict):
            return item['itemStruct']
        if 'imagePost' in item and ('music' in item or 'author' in item):
            return item
    return None


def fetch_photo(url):
    validate_url(url)
    if not _looks_like_tiktok(url):
        raise ValueError('Bu bağlantı TikTok bağlantısı değil.')

    session = requests.Session()
    session.headers.update({'User-Agent': UA, 'Accept-Language': 'tr-TR,tr;q=0.9,en;q=0.8'})
    response = session.get(url, timeout=TIMEOUT, allow_redirects=True)
    response.raise_for_status()
    final_url = response.url
    data = _extract_universal(response.text)
    item = _find_item(data)
    if not item:
        raise RuntimeError('TikTok gönderisinin medya verisi sayfada bulunamadı. Gönderi gizli, silinmiş veya TikTok erişimi engellemiş olabilir.')

    image_post = item.get('imagePost') or {}
    images = []
    for image in image_post.get('images') or []:
        urls = ((image.get('imageURL') or {}).get('urlList') or []) if isinstance(image, dict) else []
        if urls:
            images.append(urls[0])
    music = item.get('music') or {}
    audio_url = music.get('playUrl') or music.get('play_url')
    author = item.get('author') or {}
    title = item.get('desc') or item.get('title') or 'TikTok Slideshow'
    return {
        'type': 'slideshow',
        'url': final_url,
        'id': str(item.get('id') or ''),
        'title': title,
        'channel': author.get('uniqueId') or author.get('nickname') or 'TikTok',
        'thumbnail': images[0] if images else None,
        'images': images,
        'audio_url': audio_url,
        'duration': (music.get('duration') if isinstance(music, dict) else None) or 0,
        'music_title': music.get('title') if isinstance(music, dict) else None,
        'music_author': music.get('authorName') or music.get('author') if isinstance(music, dict) else None,
        'session': session,
    }


def is_tiktok_photo_url(url):
    if not _looks_like_tiktok(url):
        return False
    path = (urlparse(url).path or '').lower()
    return '/photo/' in path


def resolve_if_photo(url):
    if is_tiktok_photo_url(url):
        return fetch_photo(url)
    if not _looks_like_tiktok(url):
        return None
    try:
        parsed = urlparse(url)
        if parsed.netloc.lower().startswith('vt.') or parsed.netloc.lower().startswith('vm.'):
            session = requests.Session()
            session.headers.update({'User-Agent': UA})
            r = session.get(url, timeout=TIMEOUT, allow_redirects=True, stream=True)
            final = r.url
            r.close()
            if is_tiktok_photo_url(final):
                return fetch_photo(final)
    except requests.RequestException:
        return None
    return None


def _download_bytes(session, url, destination):
    if not isinstance(url, str) or not url.startswith('https://'):
        raise RuntimeError('TikTok medya adresi güvenli değil.')
    host = (urlparse(url).hostname or '').lower()
    if not (host.endswith('.tiktokcdn.com') or host.endswith('tiktokcdn.com') or host.endswith('.tiktokcdn-us.com') or host.endswith('tiktokcdn-us.com') or host.endswith('.ibytedtos.com') or host.endswith('ibytedtos.com') or host.endswith('.muscdn.com') or host.endswith('muscdn.com')):
        raise RuntimeError('TikTok medya adresi beklenen CDN alanından gelmiyor.')
    headers = {'User-Agent': UA, 'Referer': 'https://www.tiktok.com/'}
    with session.get(url, headers=headers, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        with open(destination, 'wb') as f:
            for chunk in r.iter_content(1024 * 128):
                if chunk:
                    f.write(chunk)


def download_photo_media(photo, mode, output_dir, stem, progress_hook=None, cancel_event=None):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    session = photo['session']
    title = safe_filename(photo.get('title') or 'TikTok Slideshow')
    if mode == 'audio':
        audio_url = photo.get('audio_url')
        if not audio_url:
            raise RuntimeError('Bu TikTok slideshow gönderisinde indirilebilir ses bulunamadı.')
        raw = output_dir / f'{stem}_{title}.source'
        final = output_dir / f'{stem}_{title}.mp3'
        try:
            _download_bytes(session, audio_url, raw)
            if cancel_event and cancel_event.is_set():
                raise InterruptedError('Kullanıcı tarafından iptal edildi.')
            cmd = ['ffmpeg', '-y', '-i', str(raw), '-vn', '-codec:a', 'libmp3lame', '-b:a', '192k', str(final)]
            proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            if proc.returncode != 0:
                raise RuntimeError('TikTok sesini MP3 formatına dönüştürme başarısız: ' + proc.stderr[-400:])
            if progress_hook:
                progress_hook({'status': 'finished', 'info_dict': {'title': title}})
            return {'title': title, 'channel': photo.get('channel','TikTok'), 'thumbnail': photo.get('thumbnail') or '', 'duration': int(photo.get('duration') or 0), 'height': 0, 'fps': 0, 'filepath': str(final), 'source_type': 'slideshow', 'audio_only': True}
        finally:
            raw.unlink(missing_ok=True)

    images = photo.get('images') or []
    if not images:
        raise RuntimeError('TikTok slideshow gönderisinde indirilebilir görsel bulunamadı.')
    image_paths = []
    concat = None
    raw_audio = None
    try:
        for i, image_url in enumerate(images, 1):
            if cancel_event and cancel_event.is_set():
                raise InterruptedError('Kullanıcı tarafından iptal edildi.')
            p = output_dir / f'{stem}_{i:02d}.jpg'
            _download_bytes(session, image_url, p)
            image_paths.append(p)
            if progress_hook:
                progress_hook({'status': 'downloading', 'downloaded_bytes': i, 'total_bytes': len(images), 'info_dict': {'title': title}, 'speed': 0, 'eta': 0})
        # Build a simple MP4 slideshow. Audio is added when available.
        concat = output_dir / f'{stem}_concat.txt'
        with concat.open('w', encoding='utf-8') as f:
            for p in image_paths:
                f.write(f"file '{p.as_posix().replace(chr(39), chr(39)+chr(92)+chr(39)+chr(39))}'\n")
                f.write('duration 3\n')
            f.write(f"file '{image_paths[-1].as_posix()}'\n")
        if photo.get('audio_url'):
            raw_audio = output_dir / f'{stem}.audio'
            try:
                _download_bytes(session, photo['audio_url'], raw_audio)
            except Exception:
                raw_audio.unlink(missing_ok=True)
                raw_audio = None
        final = output_dir / f'{stem}_{title}.mp4'
        cmd = ['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', str(concat)]
        if raw_audio:
            cmd += ['-i', str(raw_audio), '-shortest']
        cmd += ['-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2', '-r', '30', '-c:v', 'libx264', '-pix_fmt', 'yuv420p']
        if raw_audio:
            cmd += ['-c:a', 'aac']
        cmd += [str(final)]
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError('TikTok slideshow videosuna dönüştürme başarısız: ' + proc.stderr[-400:])
        if progress_hook:
            progress_hook({'status': 'finished', 'info_dict': {'title': title}})
        return {'title': title, 'channel': photo.get('channel','TikTok'), 'thumbnail': photo.get('thumbnail') or '', 'duration': int(photo.get('duration') or len(images)*3), 'height': 0, 'fps': 30, 'filepath': str(final), 'source_type': 'slideshow', 'audio_only': False}
    finally:
        concat.unlink(missing_ok=True)
        for p in image_paths:
            p.unlink(missing_ok=True)
        if raw_audio:
            raw_audio.unlink(missing_ok=True)
