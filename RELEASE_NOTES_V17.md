# VANTA ULTRA PRO MAX V17

## What changed
- Added explicit Fast, Balanced, and Resilient Quality transport profiles for yt-dlp.
- Profile selection is sent by both single and batch download flows and stored with each task.
- Format inspection continues to expose only source-reported resolutions/FPS; requested output is checked with ffprobe.
- Existing task queue, retry/backoff, cancellation, user-separated download folders, and database/session-secret layout are retained.
- Version endpoint now reports 17.0.0.

## Honest limitations
- A profile cannot make a slow source/server faster. Fast mode can help fragmented HLS/DASH sources; it is not a universal speed multiplier.
- High resolutions and frame rates are available only when the source provides them. FFmpeg/ffprobe are required for merging and output verification.
- This package does not contain personal account databases or session secrets. Keep the existing `data/` directory when upgrading an installation.
