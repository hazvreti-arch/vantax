# VANTA V17 — Clipboard Orb

Flask tabanlı, Android Termux ve masaüstü tarayıcılarında kullanılabilen yerel video indirme arayüzü.

## Özellikler
- Parlak hareketli VANTA küresi ve kullanıcı dokunuşuyla pano bağlantısı okuma
- yt-dlp ile desteklenen kaynaklardan indirme
- İndirme kuyruğu, ilerleme, hız ve tahmini süre
- Kullanıcı hesapları ve SQLite veri tabanı
- FFmpeg/ffprobe ile medya birleştirme ve çıktı doğrulama

> Pano erişimi tarayıcı izinlerine ve güvenli bağlam koşullarına bağlıdır. Erişim engellenirse bağlantıyı URL alanına yapıştırın. Yalnızca indirme hakkına sahip olduğunuz veya indirilmesine izin verilen içerikleri kullanın.

## Termux kurulumu

```bash
pkg update -y
pkg install python ffmpeg git -y
termux-setup-storage
cd ~/storage/downloads/VANTA-V17-GitHub-Ready
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
termux-wake-lock
python app.py
```

Aynı telefondaki tarayıcıdan `http://127.0.0.1:5003` adresini açın. Termux ve Flask işlemi çalışır durumda kalmalıdır.

## GitHub'a yükleme

Bu klasörün içeriğini yeni bir GitHub deposuna yükleyin. Termux üzerinden: 

```bash
git init
git branch -M main
git add .
git commit -m "Initial VANTA V17 release"
git remote add origin https://github.com/KULLANICI_ADI/DEPO_ADI.git
git push -u origin main
```

`KULLANICI_ADI` ve `DEPO_ADI` alanlarını kendi GitHub bilgilerinizle değiştirin. GitHub parolanızı veya erişim token'ınızı kaynak koduna yazmayın.

## Güvenlik ve gizlilik
- `data/`, indirmeler, veritabanları, oturum anahtarı ve sanal ortam Git tarafından izlenmez.
- Varsayılan sunucu `127.0.0.1:5003` üzerinde yalnızca cihazın kendisine açıktır.
- Bu proje tek başına internete açık üretim sunucusu olarak yapılandırılmamıştır.

## Gereksinimler
- Python 3.10+ (Termux deposundaki güncel Python önerilir)
- FFmpeg ve ffprobe
- `requirements.txt` içindeki Python paketleri
