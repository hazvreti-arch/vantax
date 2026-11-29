import threading,time,uuid
from concurrent.futures import ThreadPoolExecutor
from .config import DOWNLOAD_DIR
from .database import create_task,update_task,get_task,pending_count,duplicate_active_task,pending_count_total
from .engine import download
from .security import validate_url

class TaskManager:
    def __init__(self):
        self.pool=ThreadPoolExecutor(max_workers=3,thread_name_prefix='vanta')
        self.max_pending_per_user=20; self.max_pending_total=100; self.events={}; self.lock=threading.RLock()
    def submit(self,url,mode,quality,user_id,fps='best',preset='',allow_fallback=False):
        validate_url(url)
        if pending_count(user_id)>=self.max_pending_per_user:raise RuntimeError('Bu hesapta en fazla 20 aktif/bekleyen görev olabilir.')
        if pending_count_total()>=self.max_pending_total:raise RuntimeError('Sunucu kuyruğu dolu. Biraz sonra tekrar dene.')
        existing=duplicate_active_task(user_id,url,mode,quality,fps)
        if existing:raise RuntimeError(f'Bu bağlantı aynı ayarlarla zaten kuyrukta: {existing}')
        tid=uuid.uuid4().hex[:12]; ev=threading.Event()
        with self.lock:self.events[tid]=ev
        task={'id':tid,'url':url,'mode':mode,'quality':quality,'user_id':user_id,'max_attempts':5,'preset':preset,'fps':str(fps),'allow_fallback':bool(allow_fallback)}
        create_task(task,user_id); self.pool.submit(self._run,task,ev); return tid
    def cancel(self,tid,user_id):
        with self.lock:ev=self.events.get(tid)
        t=get_task(tid,user_id)
        if not ev or not t or t['status'] in ('done','error','cancelled'):return False
        ev.set();update_task(tid,status='cancelling');return True
    def _run(self,task,ev):
        tid=task['id']; folder=DOWNLOAD_DIR/str(task['user_id']);folder.mkdir(parents=True,exist_ok=True)
        last=''
        update_task(tid,status='running',progress=0,started=time.time(),attempt=1,requested_fps=task['fps'])
        def hook(d):
            nonlocal last
            if ev.is_set():raise InterruptedError('İptal edildi.')
            s=d.get('status')
            if s=='downloading':
                total=d.get('total_bytes') or d.get('total_bytes_estimate');got=d.get('downloaded_bytes',0)
                pct=round(got*100/total,1) if total else 0
                update_task(tid,progress=min(99.9,pct),title=d.get('info_dict',{}).get('title',''),speed=float(d.get('speed') or 0),eta=int(d.get('eta') or 0))
            elif s=='finished':update_task(tid,progress=99.9)
        try:
            for attempt in range(1,task['max_attempts']+1):
                update_task(tid,attempt=attempt,status='running' if attempt==1 else 'retrying',error='')
                try:
                    info=download(task['url'],task['mode'],task['quality'],str(folder/f'{tid}_%(title).160B.%(ext)s'),hook,ev,task['fps'],task.get('allow_fallback',False),task.get('preset','balanced'))
                    if ev.is_set():update_task(tid,status='cancelled',error='İptal edildi.');return
                    files=[p for p in folder.glob(f'{tid}_*') if p.is_file() and p.suffix.lower() not in ('.part','.source','.temp','.ytdl')]
                    if task['mode']=='audio':files=[p for p in files if p.suffix.lower()=='.mp3' and p.stat().st_size>0]
                    file=max(files,key=lambda p:p.stat().st_mtime) if files else None
                    if not file:raise RuntimeError('İndirme tamamlandı görünüyor ancak gerçek çıktı dosyası yok.')
                    actual=info.get('_actual') or {}
                    update_task(tid,status='done',progress=100,title=info.get('title','Media'),filename=file.name,channel=info.get('channel') or info.get('uploader') or '',thumbnail=info.get('thumbnail') or '',duration=int(info.get('duration') or 0),fps=float(actual.get('fps') or info.get('fps') or 0),resolution=int(actual.get('height') or info.get('height') or 0),size_bytes=file.stat().st_size,finished=time.time(),error='',provider=info.get('extractor_key') or info.get('extractor') or '',codec=actual.get('video_codec') or actual.get('audio_codec') or '',mime=actual.get('mime') or '')
                    return
                except InterruptedError:
                    update_task(tid,status='cancelled',error='İptal edildi.',finished=time.time());return
                except Exception as exc:
                    last=str(exc)[:700]
                    if attempt<task['max_attempts'] and not ev.is_set():
                        update_task(tid,status='retrying',attempt=attempt,error=f'Yeniden deneniyor ({attempt+1}/{task["max_attempts"]})')
                        # Interruptible backoff: cancellation should not wait out a full sleep.
                        if ev.wait(min(2*attempt,8)):
                            update_task(tid,status='cancelled',error='İptal edildi.',finished=time.time());return
                    else:break
            update_task(tid,status='error',error=last or 'İndirme başarısız.',finished=time.time())
        finally:
            with self.lock:self.events.pop(tid,None)
manager=TaskManager()
