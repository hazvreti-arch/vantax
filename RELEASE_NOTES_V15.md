# VANTA ULTRA PRO MAX — V15

## Changes in this build
- Rebranded the interface and cache-busted CSS/JS assets for V15.
- Added a batch-download panel for up to six URLs, one URL per line.
- Batch requests validate input shape/settings and remove duplicate URLs before queueing.
- Implemented explicit fallback format selection that descends through lower resolutions when enabled.
- Strict mode retains exact resolution/FPS selection; fallback mode probes the output so actual properties remain visible.
- Video outputs are checked for both video and audio streams.
- Retry backoff can be interrupted promptly by cancellation.
- Preset names and settings now have server-side validation.
- Health endpoint identifies the build as VANTA ULTRA PRO MAX 15.0.0.

## Checks performed
- Python compileall: passed.
- Node JavaScript syntax check: passed.
- Focused tests: 19 passed (non-Flask tests).
- Full Flask integration suite was not run because Flask is not installed in the build environment. Install `requirements.txt` on the target device before running the app.

## Upgrade safety
This ZIP intentionally does not include `data/` or a database. Keep your existing VANTA `data/` folder and take a separate backup before replacing application files.

## V15 additions
- Permanent 30-day Flask sessions; login/register creates a persistent cookie while keeping Flask’s standard cookie name.
- FFmpeg media conversion to MP4, MP3, M4A, WAV, and WebM.
- User-isolated storage file listing and safe deletion with active-task guard.
- PWA manifest, service worker registration, and install prompt.
- Browser notification opt-in for completed/failed tasks.
- Saved per-user theme, accent, defaults, and notification preferences.

## Verification status
These changes require runtime testing on the target Termux device with Flask, yt-dlp, FFmpeg, and FFprobe installed. The ZIP does not include user databases; copy the V14 `data/` directory to preserve your existing account and files.
