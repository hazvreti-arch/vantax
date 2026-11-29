# VANTA ULTRA PRO MAX V16.1 — MAX ENGINE

## Changes
- The quality selector is populated from actual inspected source heights, including 2160p/4K and 4320p/8K only when the source actually offers them.
- The FPS selector is rebuilt from the actual formats for the selected resolution; unsupported combinations are not shown after analysis.
- Server-side input validation accepts bounded numeric source heights (144–8640) and known FPS targets, while yt-dlp remains responsible for selecting a matching real source format.
- Existing strict output validation remains: a completed file is probed and a requested resolution/FPS mismatch is not marked as success.
- Compatible HLS/DASH downloads can use four concurrent fragments; network, extractor, fragment, and file-access retry resilience is increased.
- Electric-blue is the default accent for users without a saved accent preference.
- Existing V15 modules, authentication, queue, presets, media storage, and PWA routes are retained.

## Test status
- Python compileall: passed.
- Node JavaScript syntax check: passed.
- Selected engine/security/frontend contract tests: 21 passed.
- Full Flask integration tests and live provider downloads were not run in this build environment because Flask is not installed and package installation was unavailable.

## Data migration
The ZIP deliberately excludes `data/`, the SQLite database, downloaded media, and session secret. Keep the existing `data/` directory and back it up before upgrades.
