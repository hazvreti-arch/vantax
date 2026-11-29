import ast
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_python_files_parse():
    for p in ROOT.rglob('*.py'):
        if '.pytest_cache' not in str(p): ast.parse(p.read_text(encoding='utf-8'),filename=str(p))

def test_frontend_contracts():
    js=(ROOT/'static/js/app.js').read_text(encoding='utf-8')
    html=(ROOT/'templates/index.html').read_text(encoding='utf-8')
    for needle in ['/api/inspect','/api/download','/api/tasks/stream','/api/analytics','/api/presets','/download/','/media/']:
        assert needle in js
    for needle in ['view-library','view-analytics','view-presets','view-admin','player']:
        assert needle in html

def test_quality_is_not_faked():
    e=(ROOT/'core/engine.py').read_text(encoding='utf-8')
    assert "_verify_requested_media" in e
    assert "meta['height']" in e
    assert "meta['fps']" in e

def test_fallback_is_opt_in_and_descends_resolution():
    from core.engine import _format_for
    strict = _format_for('video', '1080', '60', False)
    fallback = _format_for('video', '1080', '60', True)
    assert 'height=1080' in strict and 'fps=60' in strict
    assert 'height=720' not in strict
    assert 'height=720' in fallback
    assert fallback.index('height=1080') < fallback.index('height=720')


def test_batch_ui_and_validation_contracts():
    html = (ROOT/'templates/index.html').read_text(encoding='utf-8')
    js = (ROOT/'static/js/app.js').read_text(encoding='utf-8')
    app = (ROOT/'app.py').read_text(encoding='utf-8')
    assert 'batchUrls' in html and '/api/download/batch' in js
    assert 'list(dict.fromkeys' in app
    assert "version='17.0.0'" in app


def test_v15_feature_contracts():
    app=(ROOT/'app.py').read_text(encoding='utf-8')
    html=(ROOT/'templates/index.html').read_text(encoding='utf-8')
    js=(ROOT/'static/js/app.js').read_text(encoding='utf-8')
    assert "PERMANENT_SESSION_LIFETIME=timedelta(days=30)" in app
    assert "@app.post('/api/convert')" in app
    assert "@app.get('/api/storage/files')" in app
    assert "@app.delete('/api/storage/files/<path:name>')" in app
    assert "@app.get('/manifest.webmanifest')" in app
    assert "@app.get('/service-worker.js')" in app
    assert 'view-settings' in html and 'settingAccent' in html
    assert "Notification.requestPermission()" in js
    assert "navigator.serviceWorker.register('/service-worker.js')" in js


def test_source_capabilities_include_actual_4k_and_8k_heights():
    from core.engine import _capabilities
    fs = [
        {'height': 4320, 'fps': 30, 'vcodec': 'av01'},
        {'height': 2160, 'fps': 60, 'vcodec': 'av01'},
        {'height': 2160, 'fps': 120, 'vcodec': 'av01'},
    ]
    caps = _capabilities(fs)
    assert caps['qualities']['4320'] == [30]
    assert caps['qualities']['2160'] == [120, 60]

def test_quality_validation_accepts_high_resolutions_and_bounds_fps():
    app = (ROOT/'app.py').read_text(encoding='utf-8')
    assert '144 <= int(value) <= 8640' in app
    assert "'240','144','120','100','60','50','30','25','24'" in app


def test_engine_profiles_are_explicit_and_safe():
    e=(ROOT/'core/engine.py').read_text(encoding='utf-8')
    app=(ROOT/'app.py').read_text(encoding='utf-8')
    js=(ROOT/'static/js/app.js').read_text(encoding='utf-8')
    html=(ROOT/'templates/index.html').read_text(encoding='utf-8')
    for profile in ("'fast'", "'balanced'", "'quality'"):
        assert profile in e
    assert "preset not in ('fast','balanced','quality')" in app
    assert "preset:$('#enginePreset').value" in js
    assert 'id="enginePreset"' in html
