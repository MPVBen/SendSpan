"""Pure presentation helpers for the Libadwaita shell."""
from sendspan_i18n import tr, language
from pathlib import Path
from datetime import datetime
from contextlib import nullcontext

def sizefmt(n):
    if n is None: return '—'
    for i,unit in enumerate(('B','KiB','MiB','GiB','TiB') if language()=='en' else ('o','Kio','Mio','Gio','Tio')):
        if n < 1024 or i==4:
            value=f'{n:.0f} {unit}' if i==0 else f'{n:.1f} {unit}'
            return value if language()=='en' else value.replace('.', ',')
        n /= 1024

def file_icon(path):
    p=Path(path or '')
    if path and p.is_dir(): return 'folder-symbolic'
    ext=p.suffix.lower()
    if ext in {'.png','.jpg','.jpeg','.gif','.webp','.heic','.tiff','.svg','.bmp'}: return 'image-x-generic-symbolic'
    if ext in {'.mp4','.mov','.mkv','.webm','.avi'}: return 'video-x-generic-symbolic'
    if ext in {'.zip','.tar','.gz','.7z','.rar'}: return 'package-x-generic-symbolic'
    if ext in {'.pdf','.txt','.md','.csv','.docx','.odt'}: return 'text-x-generic-symbolic'
    return 'document-open-symbolic'

def filter_rows(rows, direction='all', query='', status='all'):
    q=query.strip().casefold()
    return [r for r in rows if (direction=='all' or r['direction']==direction)
        and (status=='all' or r['status']==status)
        and (not q or q in ' '.join(str(r[k] or '') for k in ('label','target','ts')).casefold())]

def summary(rows):
    ok=[r for r in rows if r['status']=='ok']
    return (sum(r['direction']=='send' for r in ok),sum(r['direction']=='receive' for r in ok),sum(r['size'] or 0 for r in ok))

def datefmt(value):
    try: return datetime.fromisoformat(value).astimezone().strftime('%d/%m/%Y · %H:%M')
    except (TypeError,ValueError): return str(value or '')

# Bounded in-memory preview loading. Pillow is optional; the UI falls back to icons.
import io
import os
import stat
import threading
from receive_actions import local_file

PREVIEW_SUFFIXES={'.jpg','.jpeg','.png','.webp','.bmp','.tif','.tiff','.gif'}
MAX_PREVIEW_BYTES=40*1024*1024
MAX_PREVIEW_PIXELS=50_000_000
LARGE_PREVIEW_PIXELS=16_000_000
LARGE_PREVIEW_SLOT=threading.Semaphore()

def thumbnail_key(path,dest=None):
    p=Path(path)
    if p.suffix.lower() not in PREVIEW_SUFFIXES:return None
    if dest is not None:
        s=local_file(p,dest)
    else:
        # Outgoing previews are opt-in, and use only regular absolute local paths.
        try:
            if not p.is_absolute() or p.resolve(strict=True)!=p:return None
            s=p.lstat()
            if not stat.S_ISREG(s.st_mode):return None
        except (OSError,RuntimeError,ValueError):return None
    if not s or s.st_mode & 0o111 or not 0<s.st_size<=MAX_PREVIEW_BYTES:return None
    return (str(p),s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def thumbnail_png(key,dest=None):
    try:
        from PIL import Image,ImageOps
        if thumbnail_key(key[0],dest)!=key:return None
        fd=os.open(key[0],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as src:
            s=os.fstat(src.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_mode & 0o111 or (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)!=key[1:]:return None
            with Image.open(src,formats=['JPEG','PNG','WEBP','BMP','TIFF','GIF']) as im:
                pixels = im.width * im.height
                if not 0 < pixels <= MAX_PREVIEW_PIXELS:
                    return None
                # Decoders such as PNG may allocate the full image before resizing.
                slot = LARGE_PREVIEW_SLOT if pixels > LARGE_PREVIEW_PIXELS else nullcontext()
                with slot:
                    im.thumbnail((128, 128), Image.Resampling.LANCZOS)
                    thumb = ImageOps.exif_transpose(im).convert('RGBA')
                out = io.BytesIO()
                thumb.save(out, format='PNG')
                return out.getvalue()
    except Exception:
        return None

def history_path_signature(rows):
    """Detect changes to local actions, file icons and preview inputs on demand."""
    def stamp(path):
        try:
            p = Path(path)
            s = p.lstat()
            # Outgoing actions can change if the link's destination disappears.
            target_mode = p.stat().st_mode if stat.S_ISLNK(s.st_mode) else None
            return (s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns,
                    target_mode)
        except (OSError, ValueError):
            return None

    paths = dict.fromkeys(row['path'] for row in rows if row['path'])
    return tuple((path, stamp(path)) for path in paths)


class ProgressMailbox:
    """Coalesce terminal updates so a fast transfer cannot flood GTK's event queue."""
    def __init__(self):self._lock=threading.Lock(); self._value=None
    def put(self, *value):
        with self._lock:
            self._value = value
    def take(self):
        with self._lock:
            value=self._value; self._value=None; return value


def load_previews(path,default=True):
    """Preserve the previous version's behavior until the user opts out."""
    try:
        value=Path(path).read_text(encoding='utf-8').strip()
        return {'on':True,'off':False}.get(value,default)
    except (OSError, UnicodeError):
        return default


def save_previews(path, enabled):
    """Persist a single preference atomically, without touching other settings."""
    import tempfile
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,name=tempfile.mkstemp(prefix='.previews-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            f.write('on\n' if enabled else 'off\n')
            f.flush(); os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)


def peer_totals(rows, ip):
    """Only confirmed outgoing events with the exact peer IP; never infer incoming sender."""
    sent=[r for r in rows if r['direction']=='send' and r['status']=='ok' and r['target']==ip]
    return len(sent),sum(r['size'] or 0 for r in sent)


def preview_allowed(enabled, outgoing, incoming):
    return bool(enabled and (incoming or outgoing))


def device_icon(os_name):
    name=(os_name or '').casefold()
    if name in ('android','ios'):return 'phone-symbolic'
    if name in ('linux','windows','macos','darwin','freebsd','openbsd'):return 'computer-symbolic'
    return 'network-workgroup-symbolic'

def android_choices(devices):
    """Only personal Android peers, as already filtered by discover()."""
    from dashboard import valid_ip
    return [d for d in devices if str(d.get('os','')).casefold()=='android' and valid_ip(d.get('ip',''))]

def read_target(path):
    from dashboard import valid_ip
    try: value=Path(path).read_text(encoding='utf-8').strip()
    except (OSError,UnicodeError): return ''
    return value if valid_ip(value) else ''

def configure_target(ip, devices, path):
    """An explicit choice, revalidated against live personal peers by the caller."""
    from dashboard import save_favorite
    if ip not in {d['ip'] for d in android_choices(devices)}:
        raise ValueError(tr('Cet appareil Android personnel n’est plus disponible.'))
    path=Path(path)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError(tr('Chemin de configuration symbolique refusé.'))
    save_favorite(ip,path)

SHORTCUTS=(('home',tr('Accueil'),'<Ctrl>1','Ctrl+1'),('send',tr('Envoyer'),'<Ctrl>2','Ctrl+2'),('receive',tr('Réception'),'<Ctrl>3','Ctrl+3'),('text',tr('Texte et liens'),'<Ctrl>4','Ctrl+4'),('history',tr('Historique'),'<Ctrl>5','Ctrl+5'),('settings',tr('Préférences'),'<Ctrl>6','Ctrl+6'),('refresh',tr('Actualiser'),'<Ctrl>r','Ctrl+R'),('paste',tr('Partager le presse-papiers'),'<Ctrl><Shift>v',tr('Ctrl+Maj+V')))
