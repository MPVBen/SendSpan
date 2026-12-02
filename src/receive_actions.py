"""Explicit desktop actions for locally received files."""
from sendspan_i18n import tr, language
import html
import os
from pathlib import Path
import shutil
import stat
import subprocess
import threading

SLOTS = threading.BoundedSemaphore(3)
OPEN_SUFFIXES = {'.png','.jpg','.jpeg','.gif','.webp','.heic','.bmp','.tif','.tiff','.pdf','.txt','.csv','.mp4','.mkv','.mov','.mp3','.wav','.flac','.ogg'}

def destination():
    p = Path(subprocess.check_output(['/usr/bin/xdg-user-dir','DOWNLOAD'], text=True, timeout=5).rstrip('\n'))
    if not p.is_absolute(): raise ValueError(tr('Dossier Téléchargements invalide'))
    return (p/'Taildrop').resolve()

def local_file(path, dest):
    p = Path(path)
    if p.parent != dest: return None
    try:
        s = p.lstat()
        return s if stat.S_ISREG(s.st_mode) else None
    except OSError: return None

def can_open(path, dest):
    s = local_file(path,dest)
    return bool(s and not s.st_mode & 0o111 and Path(path).suffix.lower() in OPEN_SUFFIXES)

def sizefmt(n):
    for i,unit in enumerate(('B','KiB','MiB','GiB','TiB') if language()=='en' else ('o','Kio','Mio','Gio','Tio')):
        if n < 1024 or i==4: return f'{n:.1f} {unit}'
        n /= 1024

def plain(title,body):
    try:
        subprocess.run(['/usr/bin/notify-send','--app-name=SendSpan','--icon=folder-download-symbolic','--',title,html.escape(body)],timeout=5,check=False)
    except (OSError,subprocess.TimeoutExpired): pass

def act(action,path,dest):
    if action=='folder':
        subprocess.Popen(['/usr/bin/nautilus',str(dest)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return
    if path is None or not local_file(path,dest):
        raise ValueError(tr('Le fichier a été déplacé, supprimé ou remplacé par un lien.'))
    if action=='show':
        subprocess.Popen(['/usr/bin/nautilus','--select',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    elif action=='open' and can_open(path,dest):
        subprocess.Popen(['/usr/bin/xdg-open',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    elif action=='copy' and shutil.which('wl-copy'):
        subprocess.run(['wl-copy','--type','text/plain'],input=str(path),text=True,timeout=8,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    else: raise ValueError(tr('Action indisponible pour ce fichier.'))

def notify_batch(item, count, dest):
    if item is not None:
        path, size = item
        title = tr('Fichier reçu')
        body = f'{path.name} · {sizefmt(size)}'
    else:
        path = None
        title = tr('Fichiers reçus')
        body = f"{count}{tr(' fichier(s) · Dossier Taildrop')}"
    # Never block the receiver waiting for notification interaction. At most 3 workers.
    interactive=SLOTS.acquire(blocking=False)
    def work():
        try:
            if not interactive:
                plain(title,body); return
            args=['/usr/bin/notify-send','--app-name=SendSpan','--icon=folder-download-symbolic','--wait']
            if path and can_open(path,dest): args+=['--action=open='+tr('Ouvrir')]
            if path: args+=['--action=show='+tr('Afficher dans Nautilus')]
            else: args+=['--action=folder='+tr('Ouvrir Taildrop')]
            if path and shutil.which('wl-copy'): args+=['--action=copy='+tr('Copier le chemin')]
            result=subprocess.run(args+['--',title,html.escape(body)],capture_output=True,text=True,timeout=90,check=False)
            if result.returncode: plain(title,body); return
            action=result.stdout.strip()
            if action in ('open','show','folder','copy'): act(action,path,dest)
        except subprocess.TimeoutExpired: pass
        except (OSError,ValueError,subprocess.CalledProcessError) as e: plain(tr('SendSpan · Action impossible'),str(e))
        finally:
            if interactive: SLOTS.release()
    if interactive: threading.Thread(target=work,daemon=True).start()
    else: # At saturation, a plain notification takes no interactive worker.
        plain(title,body)

