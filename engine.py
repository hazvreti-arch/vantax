import json
import shutil
import subprocess
from pathlib import Path

from .security import validate_url
from .tiktok import resolve_if_photo, download_photo_media


QUALITY_CHOICES = ('4320', '2160', '1440', '1080', '720', '576', '540', '480', '360', '240', '144')
FPS_CHOICES = (240, 120, 60, 50, 30, 25, 24)


def _ydl():
    try:
        import yt_dlp
        return yt_dlp
    except ImportError:
        raise RuntimeError('yt-dlp kurulu değil. requirements.txt kurulumunu çalıştır.')


def dependencies():
    try:
        import yt_dlp
        return {
            'yt_dlp': True,
            'yt_dlp_version': getattr(yt_dlp.version, '__version__', 'kurulu'),
            'ffmpeg': bool(shutil.which('ffmpeg')),
            'ffprobe': bool(shutil.which('ffprobe')),
        }
    except Exception:
        return {'yt_dlp': False, 'yt_dlp_version': None, 'ffmpeg': bool(shutil.which('ffmpeg')), 'ffprobe': bool(shutil.which('ffprobe'))}


def _formats(info):
    out = []
    seen = set()
    for f in info.get('formats') or []:
        h = f.get('height')
        fps = f.get('fps')
        ext = f.get('ext')
        v = f.get('vcodec')
        a = f.get('acodec')
        size = f.get('filesize') or f.get('filesize_approx')
        if not h and not a:
            continue
        key = (h, fps, ext, v, a, size)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            'format_id': f.get('format_id'), 'height': h, 'width': f.get('width'),
            'fps': fps, 'ext': ext, 'vcodec': v, 'acodec': a, 'size': size,
            'tbr': f.get('tbr'), 'dynamic_range': f.get('dynamic_range'),
        })
    return out


def _video_formats(fs):
    return [f for f in fs if f.get('height') and f.get('vcodec') not in (None, 'none') and f.get('fps')]


def _capabilities(fs):
    videos = _video_formats(fs)
    # Report every real source height, not just a hard-coded marketing list.
    heights = sorted({int(f['height']) for f in videos if f.get('height')}, reverse=True)
    result = {
        'best': sorted({int(round(float(f['fps']))) for f in videos if f.get('fps')}, reverse=True),
        'qualities': {},
    }
    for q in sorted(set(QUALITY_CHOICES) | {str(h) for h in heights}, key=lambda value: int(value), reverse=True):
        h = int(q)
        fps = sorted({int(round(float(f['fps']))) for f in videos if int(f.get('height') or 0) == h}, reverse=True)
        result['qualities'][q] = fps
    return result


def inspect_url(url):
    validate_url(url)
    photo = resolve_if_photo(url)
    if photo:
        return {
            'title': photo['title'], 'channel': photo['channel'], 'thumbnail': photo['thumbnail'],
            'duration': photo['duration'], 'type': 'slideshow', 'source_type': 'slideshow',
            'has_audio': bool(photo.get('audio_url')), 'image_count': len(photo.get('images') or []),
            'music_title': photo.get('music_title'), 'music_author': photo.get('music_author'),
            'extractor': 'TikTok', 'webpage_url': photo['url'], 'formats': [],
            'resolutions': [], 'fps_options': [], 'capabilities': {'best': [], 'qualities': {}},
            'filesize': None, 'width': None, 'height': None, 'fps': None,
        }

    ydl = _ydl()
    opts = {'quiet': True, 'no_warnings': True, 'skip_download': True, 'extract_flat': False, 'noplaylist': True}
    with ydl.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=False)
    fs = _formats(info)
    videos = _video_formats(fs)
    heights = sorted({int(f['height']) for f in videos}, reverse=True)
    fps = sorted({float(f['fps']) for f in videos}, reverse=True)
    resolutions = []
    for h in heights:
        resolutions.append({
            'height': h,
            'label': f'{h}p',
            'fps': sorted({float(f['fps']) for f in videos if int(f['height']) == h}, reverse=True),
        })
    return {
        'title': info.get('title') or 'Media',
        'channel': info.get('channel') or info.get('uploader') or 'Bilinmiyor',
        'duration': info.get('duration'), 'thumbnail': info.get('thumbnail'),
        'extractor': info.get('extractor_key'), 'webpage_url': info.get('webpage_url'),
        'width': info.get('width'), 'height': info.get('height'), 'fps': info.get('fps'),
        'formats': fs, 'resolutions': resolutions, 'fps_options': fps,
        'capabilities': _capabilities(fs),
        'filesize': info.get('filesize') or info.get('filesize_approx'),
    }


def _format_for(mode, quality, fps='best', allow_fallback=False):
    if mode == 'audio':
        return 'bestaudio[acodec!=none]/best[acodec!=none]'

    fps_value = None if fps in (None, '', 'best') else int(float(fps))
    if quality == 'best':
        video = 'bestvideo'
        progressive = 'best'
        if fps_value is not None:
            video += f'[fps={fps_value}]'
            progressive += f'[fps={fps_value}]'
        exact = f'{video}+bestaudio/{progressive}'
        if not allow_fallback:
            return exact
        # Explicit fallback can drop the FPS constraint, but the final file is
        # probed and the UI reports its actual resolution/FPS.
        return f'{exact}/bestvideo+bestaudio/best'

    h = int(quality)
    video = f'bestvideo[height={h}]'
    progressive = f'best[height={h}]'
    if fps_value is not None:
        video += f'[fps={fps_value}]'
        progressive += f'[fps={fps_value}]'
    exact = f'{video}+bestaudio/{progressive}'
    if not allow_fallback:
        return exact

    # Fallback is opt-in and descends to lower source resolutions only.
    # Prefer the requested FPS ceiling where possible; actual output is probed.
    candidates = [exact]
    for fallback_h in (1440, 1080, 720, 480, 360):
        if fallback_h >= h:
            continue
        v = f'bestvideo[height={fallback_h}]'
        p = f'best[height={fallback_h}]'
        if fps_value is not None:
            v += f'[fps<={fps_value}]'
            p += f'[fps<={fps_value}]'
        candidates.append(f'{v}+bestaudio/{p}')
    candidates.append('bestvideo+bestaudio/best')
    return '/'.join(candidates)


def _probe(path: Path):
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        raise RuntimeError('ffprobe bulunamadı. Termux: pkg install ffmpeg')
    cmd = [
        ffprobe, '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if p.returncode != 0:
        raise RuntimeError(f'Medya doğrulanamadı: {p.stderr.strip()[:300]}')
    try:
        data = json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError('ffprobe geçerli bir medya bilgisi döndürmedi.') from exc
    streams = data.get('streams') or []
    video = next((s for s in streams if s.get('codec_type') == 'video'), None)
    audio = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    fps = 0.0
    if video:
        raw = video.get('avg_frame_rate') or video.get('r_frame_rate') or '0/1'
        try:
            n, d = raw.split('/', 1)
            fps = float(n) / float(d) if float(d) else 0.0
        except Exception:
            fps = 0.0
    return {
        'width': int(video.get('width') or 0) if video else 0,
        'height': int(video.get('height') or 0) if video else 0,
        'fps': fps,
        'video_codec': video.get('codec_name') if video else '',
        'audio_codec': audio.get('codec_name') if audio else '',
        'has_video': bool(video), 'has_audio': bool(audio),
        'duration': float((data.get('format') or {}).get('duration') or 0),
        'mime': (data.get('format') or {}).get('format_name',''),
    }


def probe_media(path: Path):
    return _probe(Path(path))


def _verify_requested_media(path: Path, quality: str, fps: str):
    meta = _probe(path)
    if not meta['has_video']:
        raise RuntimeError('Video çıktısında video akışı bulunamadı.')
    if not meta['has_audio']:
        raise RuntimeError('Video çıktısında ses akışı bulunamadı.')
    if quality != 'best':
        requested_h = int(quality)
        if abs(meta['height'] - requested_h) > 16:
            raise RuntimeError(f'İstenen {requested_h}p çıktı yerine {meta["height"]}p oluştu. Görev başarılı sayılmadı.')
    if fps not in (None, '', 'best'):
        requested_fps = int(float(fps))
        if meta['fps'] + 0.75 < requested_fps:
            raise RuntimeError(f'İstenen {requested_fps} FPS çıktı yerine yaklaşık {meta["fps"]:.2f} FPS oluştu. Görev başarılı sayılmadı.')
    return meta


def download(url, mode, quality, outtmpl, progress_hook, cancel_event, fps='best', allow_fallback=False, preset='balanced'):
    validate_url(url)
    photo = resolve_if_photo(url)
    if photo:
        stem = Path(outtmpl).name.split('%(title)', 1)[0].rstrip('._')
        return download_photo_media(photo, mode, Path(outtmpl).parent, stem, progress_hook, cancel_event)

    ydl = _ydl()
    if mode == 'audio':
        fmt = 'bestaudio[acodec!=none]/best[acodec!=none]'
        post = [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}]
    else:
        fmt = _format_for(mode, quality, fps, allow_fallback)
        post = []

    def hook(data):
        if cancel_event.is_set():
            raise InterruptedError('Kullanıcı tarafından iptal edildi.')
        progress_hook(data)

    # Profiles tune transport behavior; source quality is still controlled by the
    # real format selector above. Higher fragment concurrency is only useful for
    # fragmented HLS/DASH sources and is not advertised as a universal speed boost.
    profiles = {
        'fast': {'retries': 6, 'fragment_retries': 6, 'extractor_retries': 3, 'file_access_retries': 3, 'concurrent_fragment_downloads': 8, 'socket_timeout': 18},
        'balanced': {'retries': 10, 'fragment_retries': 10, 'extractor_retries': 5, 'file_access_retries': 5, 'concurrent_fragment_downloads': 4, 'socket_timeout': 25},
        'quality': {'retries': 15, 'fragment_retries': 15, 'extractor_retries': 8, 'file_access_retries': 8, 'concurrent_fragment_downloads': 3, 'socket_timeout': 35},
    }
    tuning = profiles.get(str(preset).lower(), profiles['balanced'])
    opts = {
        'format': fmt, 'outtmpl': outtmpl, 'noplaylist': True, 'progress_hooks': [hook],
        'quiet': True, 'no_warnings': True, 'continuedl': True,
        **tuning,
        'retry_sleep': {'http': 2, 'fragment': 2, 'file_access': 1, 'extractor': 2},
        'postprocessors': post, 'restrictfilenames': True, 'merge_output_format': 'mp4',
    }
    with ydl.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
        prepared = Path(y.prepare_filename(info))
        if mode == 'audio':
            candidates = [prepared.with_suffix('.mp3')]
            candidates += sorted(prepared.parent.glob(prepared.stem + '*.mp3'))
            final = next((p for p in candidates if p.is_file() and p.stat().st_size > 0), None)
            if final is None:
                raise RuntimeError('MP3 oluşturulamadı: FFmpeg post-processing çıktı dosyasını üretmedi.')
            meta = _probe(final)
            if not meta['has_audio']:
                raise RuntimeError('MP3 dosyası oluşturuldu ancak içinde ses akışı bulunamadı.')
            info['filepath'] = str(final); info['ext'] = 'mp3'
            info['_actual'] = meta
        else:
            candidates = [prepared]
            if prepared.suffix.lower() != '.mp4':
                candidates.append(prepared.with_suffix('.mp4'))
            candidates += sorted(prepared.parent.glob(prepared.stem + '.*'))
            final = next((p for p in candidates if p.is_file() and p.stat().st_size > 0 and p.suffix.lower() not in ('.part', '.source', '.temp')), None)
            if final is None:
                raise RuntimeError('Video tamamlandı görünüyor ancak çıktı dosyası bulunamadı.')
            meta = _probe(final) if allow_fallback else _verify_requested_media(final, quality, fps)
            if not meta['has_video'] or not meta['has_audio']:
                raise RuntimeError('Video çıktısında görüntü ve ses akışlarının ikisi de bulunmalı.')
            if not allow_fallback and quality != 'best' and meta['height'] != int(quality):
                raise RuntimeError(f'İstenen {quality}p yerine {meta["height"]}p oluştu.')
            info['filepath'] = str(final); info['ext'] = final.suffix.lstrip('.'); info['_actual'] = meta
        return info
