#!/usr/bin/python3
"""SendSpan 1.2: standalone GTK 4 transfer window; local history."""
from sendspan_meta import APP_ID
from sendspan_i18n import tr
import argparse
import collections
import errno
from history import record
from devices import discover
from ui_logic import ProgressMailbox, read_target
import html
import os
from pathlib import Path
import pty
import re
import select
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
PROGRESS = re.compile(r'(\d{1,3}(?:\.\d+)?)%\s+ETA\s+(?:\d{2}:\d{2}:\d{2}|-)\s*$')

class Cancelled(Exception):
    pass

def check(cancel):
    if cancel.is_set():
        raise Cancelled()

def kind(path):
    if path.resolve(strict=True)!=path: raise ValueError(tr('Chemin de configuration symbolique refusé.'))
    mode = path.lstat().st_mode
    if stat.S_ISREG(mode): return 'file'
    if stat.S_ISDIR(mode): return 'dir'
    raise ValueError(f"{tr('Lien symbolique ou fichier spécial non pris en charge : ')}{path}")

def make_zip(source, dest, cancel):
    """Store regular files without following symlinks; preserve empty directories."""
    def walk(path, z):
        check(cancel)
        arc = path.relative_to(source.parent).as_posix()
        if kind(path) == 'dir':
            z.write(path, arc + '/')
            for child in sorted(path.iterdir()):
                walk(child, z)
        else:
            info = zipfile.ZipInfo.from_file(path, arc, strict_timestamps=False)
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,'rb') as src, z.open(info, 'w', force_zip64=True) as out:
                if not stat.S_ISREG(os.fstat(src.fileno()).st_mode): raise ValueError(tr('Fichier ordinaire requis.'))
                while True:
                    check(cancel)
                    chunk = src.read(1024 * 1024)
                    if not chunk: break
                    out.write(chunk)
    with zipfile.ZipFile(dest, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as z:
        walk(source, z)

def parse_progress(line):
    line = ANSI.sub('', line).strip()
    m = PROGRESS.search(line)
    if m:
        return min(1.0, max(0.0, float(m[1])/100))
    return None

def send_file(path, target, cancel, progress, executable='/usr/bin/tailscale'):
    """A PTY enables Tailscale's native terminal progress. Exit code decides success."""
    check(cancel)
    master, slave = pty.openpty()
    proc = None
    recent = collections.deque(maxlen=8)
    buffer = ''
    def consume(chunk):
        nonlocal buffer
        buffer += chunk.decode('utf-8', errors='replace')
        lines = re.split(r'[\r\n]', buffer)
        buffer = lines.pop()[-8192:]
        for line in lines:
            clean = ANSI.sub('', line).strip()
            if not clean: continue
            fraction = parse_progress(clean)
            if fraction is not None:
                progress(fraction, clean)
            else:
                recent.append(clean)
    try:
        proc = subprocess.Popen([executable, 'file', 'cp', '--verbose', str(path), target+':'],
                                stdin=subprocess.DEVNULL, stdout=slave, stderr=slave,
                                start_new_session=True)
        os.close(slave); slave = None
        while True:
            check(cancel)
            if select.select([master], [], [], 0.15)[0]:
                try: chunk = os.read(master, 16384)
                except OSError as e:
                    if e.errno != errno.EIO: raise
                    chunk = b''
                if chunk: consume(chunk)
                elif proc.poll() is not None: break
                else: time.sleep(0.05)
            if proc.poll() is not None:
                # A descendant retaining the PTY must not keep this drain alive.
                for _ in range(64):
                    if not select.select([master], [], [], 0)[0]:
                        break
                    try: chunk = os.read(master, 16384)
                    except OSError: break
                    if not chunk: break
                    consume(chunk)
                break
        consume(b'\n')
        rc = proc.wait()
        if rc:
            raise RuntimeError('\n'.join(recent)[-1600:] or f"{tr('Tailscale : code ')}{rc}")
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
        os.close(master)
        if slave is not None: os.close(slave)

def run_transfer(paths, target, cancel, update, executable='/usr/bin/tailscale'):
    count = 0
    current_path = None
    started = None
    size = None
    cache = Path(os.environ.get('XDG_CACHE_HOME', Path.home()/'.cache'))/'sendspan'
    try:
        check(cancel)
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not paths: raise ValueError(tr('Aucun fichier sélectionné.'))
        if target not in {d['ip'] for d in discover()}:
            raise ValueError(tr('Destinataire personnel indisponible.'))
        for path in paths:
            check(cancel)
            if not path.is_absolute(): raise ValueError(tr('Chemin non local.'))
            kind(path)
        with tempfile.TemporaryDirectory(prefix='transfer-', dir=cache) as tmp:
            for index, path in enumerate(paths):
                check(cancel)
                current_path = path
                started = time.monotonic()
                size = None
                label = f'{index+1}/{len(paths)} · {path.name}'
                payload = path
                if kind(path) == 'dir':
                    if cache.resolve().is_relative_to(path.resolve()):
                        raise ValueError(tr('Ce dossier contient le cache de SendSpan. Sélectionne un sous-dossier plus précis.'))
                    if not path.name: raise ValueError(tr('Le dossier racine ne peut pas être envoyé.'))
                    # Separate directories prevent equal archive names colliding locally.
                    scratch = Path(tmp)/str(index); scratch.mkdir()
                    payload = scratch/(path.name+'.zip')
                    update(label, tr('Préparation de l’archive ZIP…'), None, index/len(paths))
                    make_zip(path, payload, cancel)
                size = payload.stat().st_size
                update(label, tr('Envoi en cours…'), None, index/len(paths))
                def on_progress(fraction, detail):
                    update(label, detail, fraction, (index+min(fraction,.999))/len(paths))
                send_file(payload, target, cancel, on_progress, executable)
                count += 1
                record('send','ok',path.name,str(path),target,size,time.monotonic()-started)
                current_path = None
                update(label, tr('Transfert confirmé'), 1.0, count/len(paths))
        return 'ok', count, tr('Tous les éléments ont été envoyés.')
    except Cancelled:
        record('send','cancel',current_path.name if current_path else tr('Sélection'),str(current_path) if current_path else None,target,size if current_path else None,time.monotonic()-started if current_path else None,tr('Annulation demandée'))
        return 'cancel', count, tr('Annulation demandée. Les éléments déjà envoyés restent sur le Samsung.')
    except Exception as e:
        record('send','error',current_path.name if current_path else tr('Sélection'),str(current_path) if current_path else None,target,size if current_path else None,time.monotonic()-started if current_path else None,str(e)[:1600])
        return 'error', count, str(e)

def notify(title, body):
    try:
        subprocess.run(['/usr/bin/notify-send','--app-name=SendSpan','--',title,html.escape(body)], timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired): pass

def main():
    import gi
    gi.require_version('Gtk','4.0')
    from gi.repository import Gtk, Gio, GLib, Pango
    parser=argparse.ArgumentParser()
    parser.add_argument('--target')
    parser.add_argument('paths',nargs='+')
    args=parser.parse_args()
    paths = [Path(p) for p in args.paths]
    target = args.target or read_target(Path.home()/'.config/airdrop-maison/target')
    cancel = threading.Event()
    GLib.set_prgname(APP_ID)
    app = Gtk.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
    def activate(app):
        win = Gtk.ApplicationWindow(application=app, title=tr('SendSpan · Envoi'))
        win.set_default_size(480, 290)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ('top','bottom','start','end'): getattr(box,'set_margin_'+side)(20)
        win.set_child(box)
        heading = Gtk.Label(label=tr('Envoi vers ')+target if target else tr('Aucun téléphone configuré.'), xalign=0)
        heading.add_css_class('title-2'); box.append(heading)
        current = Gtk.Label(label=tr('Préparation…'), xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
        box.append(current)
        bar = Gtk.ProgressBar(show_text=True); box.append(bar)
        total = Gtk.ProgressBar(show_text=True); total.set_text(tr('Ensemble de la sélection')); box.append(total)
        details = Gtk.Label(label='', xalign=0, wrap=True, selectable=True)
        box.append(details)
        button = Gtk.Button(label=tr('Annuler')); button.set_halign(Gtk.Align.END); box.append(button)
        state = {'done':False,'pulse':True}
        mailbox = ProgressMailbox()
        def stop(*args):
            if state['done']: win.close(); return
            cancel.set(); button.set_sensitive(False); details.set_text(tr('Annulation en cours…'))
        button.connect('clicked',stop)
        def close(*args):
            if state['done']: return False
            stop(); return True
        win.connect('close-request',close)
        def tick():
            update = mailbox.take()
            if not cancel.is_set():
                if update:
                    display(*update)
                if state['pulse']:
                    bar.pulse()
            return True

        timer = GLib.timeout_add(100, tick)

        def display(label, detail, fraction, overall):
            current.set_text(label)
            details.set_text(detail[:600])
            state['pulse'] = fraction is None
            if fraction is None: bar.set_text(tr('En cours…'))
            else:
                bar.set_fraction(fraction); bar.set_text(f'{fraction:.0%}')
            total.set_fraction(overall)
        def finish(result):
            status, count, message = result
            GLib.source_remove(timer)
            state['done']=True; state['pulse']=False
            current.set_text(f"{count}/{len(paths)}{tr(' élément(s) confirmé(s)')}")
            details.set_text(message)
            if status=='ok':
                bar.set_fraction(1); total.set_fraction(1); bar.set_text(tr('Terminé'))
            else: bar.set_text(tr('Annulé') if status=='cancel' else tr('Échec'))
            button.set_label(tr('Fermer')); button.set_sensitive(True)
            if status=='ok':
                GLib.timeout_add_seconds(2, lambda: (win.close(),False)[1])
            return False
        def work():
            try:
                if not target:
                    raise ValueError(tr('Aucun téléphone configuré.'))
                result = run_transfer(paths,target,cancel,mailbox.put)
            except Exception as e:
                record('send','error',tr('Sélection'),target=target,detail=str(e))
                result=('error',0,str(e))
            GLib.idle_add(finish,result)
            status,count,message=result
            notify({'ok':tr('Envoi terminé'),'error':tr('Envoi incomplet ou échoué'),'cancel':tr('Envoi annulé')}[status],f"{count}/{len(paths)}{tr(' élément(s) confirmé(s). ')}"+message[-500:])
        win.present(); threading.Thread(target=work,daemon=False).start()
    app.connect('activate',activate)
    return app.run([])

if __name__=='__main__':
    sys.exit(main())

