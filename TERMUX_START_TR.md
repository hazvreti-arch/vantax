# VANTA V17 Clipboard Orb — Termux

1. Extract this ZIP into `~/storage/downloads`.
2. In Termux:

```sh
cd ~/storage/downloads/vanta_build
pkg update -y
pkg install python ffmpeg -y
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

3. Open `http://127.0.0.1:5003` on the same phone.
4. Create/login to your VANTA account. Copy a supported video URL, return to VANTA and tap the glowing orb.

Clipboard reading happens only after the user taps the orb. Android/browser permission rules may block clipboard reads; if so, paste the URL into the normal URL field. Keep Termux running while downloads are active.
