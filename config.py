from pathlib import Path
BASE_DIR=Path(__file__).resolve().parent.parent
DATA_DIR=BASE_DIR/'data'; DOWNLOAD_DIR=DATA_DIR/'downloads'; LOG_DIR=DATA_DIR/'logs'; DB_PATH=DATA_DIR/'vanta.sqlite3'
HOST='127.0.0.1'; PORT=5003
for p in (DATA_DIR,DOWNLOAD_DIR,LOG_DIR): p.mkdir(parents=True,exist_ok=True)
