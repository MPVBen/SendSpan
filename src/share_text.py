#!/usr/bin/python3
"""Explicit text sharing over existing Taildrop, no listener or clipboard watcher."""
from sendspan_i18n import tr
import argparse
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime
from devices import discover
from history import record
from transfer import send_file, Cancelled, notify

MAX_BYTES = 1024 * 1024
BASE = Path(__file__).parent

def encode_text(text):
    if not text.strip(): raise ValueError(tr('Le texte est vide.'))
    if '\x00' in text: raise ValueError(tr('Caractère nul non pris en charge.'))
    data = text.encode('utf-8')
    if len(data) > MAX_BYTES: raise ValueError(tr('Limite : 1 Mio de texte UTF-8.'))
    return data

def read_text(path):
    # Only regular files; do not follow a symlink or block on special files.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise ValueError(tr('Fichier ordinaire requis.'))
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES: raise ValueError(tr('Limite : 1 Mio de texte.'))
    result = data.decode('utf-8-sig')
    if '\x00' in result: raise ValueError(tr('Ce fichier ne semble pas être du texte.'))
    return result

def share(text, target, cancel, progress, *, discover_fn=discover, send_fn=send_file, record_fn=record):
    started=time.monotonic(); size=None
    try:
        if cancel.is_set():
            raise Cancelled()
        data=encode_text(text); size=len(data)
        if target not in {d['ip'] for d in discover_fn()}: raise ValueError(tr('Destinataire personnel indisponible.'))
        if cancel.is_set(): raise Cancelled()
        with tempfile.TemporaryDirectory(prefix='tailshare-text-') as tmp:
            name='SendSpan-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.txt'
            p=Path(tmp)/name
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as f: f.write(data)
            send_fn(p,target,cancel,progress)
        state='ok'; message=tr('Texte envoyé au format .txt.')
    except Cancelled:
        state='cancel'; message=tr('Annulation demandée ; un fichier déjà reçu peut rester sur le destinataire.')
    except Exception:
        # Never put clipboard contents, temporary paths or raw CLI output into the journal.
        state='error'; message=tr('Envoi impossible. Vérifie Tailscale, Taildrop et le destinataire.')
    record_fn('send',state,tr('Texte partagé'),target=target,size=size,seconds=time.monotonic()-started,detail=tr('Contenu non journalisé.'))
    return state,message

def main():
    import gi
    gi.require_version('Gtk','4.0')
    from gi.repository import Gtk, Gio, GLib
    parser=argparse.ArgumentParser(); parser.add_argument('--open'); parser.add_argument('--paste',action='store_true'); args=parser.parse_args()
    app=Gtk.Application(application_id='io.github.mpvben.sendspan',flags=Gio.ApplicationFlags.NON_UNIQUE)
    def activate(app):
        win=Gtk.ApplicationWindow(application=app,title='SendSpan · Texte et liens'); win.set_default_size(600,460)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        for side in ('top','bottom','start','end'): getattr(box,'set_margin_'+side)(16)
        win.set_child(box)
        heading=Gtk.Label(label='Partager du texte ou un lien',xalign=0); heading.add_css_class('title-2'); box.append(heading)
        desc=Gtk.Label(label=tr('Aperçu avant envoi · fichier UTF-8 · aucun partage automatique'),wrap=True,xalign=0); box.append(desc)
        actions=Gtk.Box(spacing=8); box.append(actions)
        def button(parent,label,callback):
            b=Gtk.Button(label=label); b.connect('clicked',lambda *_:callback()); parent.append(b); return b
        scroll=Gtk.ScrolledWindow(vexpand=True); box.append(scroll)
        editor=Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR,top_margin=8,bottom_margin=8,left_margin=8,right_margin=8); scroll.set_child(editor); buf=editor.get_buffer()
        def content(): return buf.get_text(buf.get_start_iter(),buf.get_end_iter(),True)
        size_label=Gtk.Label(xalign=0); box.append(size_label)
        def count(*_): size_label.set_text(f'{len(content().encode("utf-8")):,} octets · max. 1 Mio')
        buf.connect('changed',count); count()
        info=Gtk.Label(xalign=0,wrap=True,selectable=True); box.append(info)
        controls=Gtk.Box(spacing=8); box.append(controls)
        picker=Gtk.DropDown.new_from_strings([tr('Recherche des appareils…')]); picker.set_hexpand(True); controls.append(picker)
        state={'devices':[],'busy':False,'loading':False,'cancel':None,'revision':0}
        def changed(*_): state['revision']+=1
        buf.connect('changed',changed)
        def paste():
            rev=state['revision']
            def ready(clip,result,*_):
                try:
                    text=clip.read_text_finish(result)
                    if state['busy'] or rev!=state['revision']: return
                    if text is None: info.set_text(tr('Aucun texte dans le presse-papiers.')); return
                    if len(text.encode('utf-8'))>MAX_BYTES: raise ValueError('Presse-papiers trop volumineux.')
                    buf.set_text(text); info.set_text(tr('Texte chargé. Vérifie-le avant envoi.'))
                except Exception as e: info.set_text(str(e))
            win.get_clipboard().read_text_async(None,ready)
        def copy():
            win.get_clipboard().set(content()); info.set_text(tr('Texte copié dans le presse-papiers.'))
        def load(path):
            try: buf.set_text(read_text(path)); info.set_text(tr('Texte chargé depuis ')+Path(path).name)
            except Exception as e: info.set_text(tr('Lecture impossible : ')+str(e))
        def choose_file():
            chooser=Gtk.FileChooserNative.new(tr('Ouvrir un texte reçu'),win,Gtk.FileChooserAction.OPEN,tr('Ouvrir'),tr('Annuler'))
            try:
                folder=Path(subprocess.check_output(['/usr/bin/xdg-user-dir','DOWNLOAD'],text=True,timeout=2).strip())/'Taildrop'
                chooser.set_current_folder(Gio.File.new_for_path(str(folder)))
            except Exception: pass
            def response(d,r):
                if r==Gtk.ResponseType.ACCEPT and not state['busy']:
                    f=d.get_file(); path=f.get_path() if f else None
                    if path: load(path)
                d.destroy()
            chooser.connect('response',response); chooser.show()
        paste_btn=button(actions,tr('Coller'),paste); copy_btn=button(actions,tr('Copier'),copy); open_btn=button(actions,tr('Ouvrir un texte reçu…'),choose_file)
        def refresh():
            state['loading']=True; refresh_btn.set_sensitive(False); send_btn.set_sensitive(False)
            def done(devs,error):
                state['loading']=False; state['devices']=devs
                picker.set_model(Gtk.StringList.new([f"{d['name']} · {d['os']} · {d['ip']}" for d in devs] or [tr('Aucun appareil disponible')]))
                try: preferred=(Path.home()/'.config/airdrop-maison/target').read_text().strip()
                except OSError: preferred=''
                if devs: picker.set_selected(next((i for i,d in enumerate(devs) if d['ip']==preferred),0))
                refresh_btn.set_sensitive(True); send_btn.set_sensitive(bool(devs)); picker.set_sensitive(bool(devs))
                if error: info.set_text(error)
                return False
            def work():
                try: GLib.idle_add(done,discover(),None)
                except Exception as e: GLib.idle_add(done,[],str(e))
            threading.Thread(target=work,daemon=True).start()
        def send():
            if state['busy'] or state['loading']: return
            idx=picker.get_selected()
            if idx>=len(state['devices']): return
            text=content(); target=state['devices'][idx]['ip']
            try: encode_text(text)
            except ValueError as e: info.set_text(str(e)); return
            state['busy']=True; cancel=threading.Event(); state['cancel']=cancel
            for w in (paste_btn,copy_btn,open_btn,refresh_btn,send_btn,picker): w.set_sensitive(False)
            editor.set_editable(False); stop_btn.set_sensitive(True); info.set_text(tr('Envoi en cours…'))
            def progress(fraction,detail): GLib.idle_add(info.set_text,f'Envoi en cours… {fraction:.0%}')
            def done(result):
                status,message=result; state['busy']=False
                for w in (paste_btn,copy_btn,open_btn,refresh_btn,send_btn,picker): w.set_sensitive(True)
                editor.set_editable(True); stop_btn.set_sensitive(False); info.set_text(message)
                return False
            def work():
                result=share(text,target,cancel,progress); GLib.idle_add(done,result); notify('SendSpan · Texte',result[1])
            threading.Thread(target=work,daemon=False).start()
        def stop():
            if state['busy']: state['cancel'].set(); stop_btn.set_sensitive(False); info.set_text(tr('Annulation demandée…'))
        refresh_btn=button(controls,tr('Actualiser'),refresh); send_btn=button(controls,tr('Envoyer'),send); send_btn.add_css_class('suggested-action'); stop_btn=button(controls,tr('Annuler'),stop); stop_btn.set_sensitive(False)
        def close(*_):
            if state['busy']: stop(); return True
            return False
        win.connect('close-request',close); win.present(); refresh()
        if args.open: load(args.open)
        elif args.paste:
            # Wait for an active window on Wayland before requesting clipboard contents.
            def active(w,*_):
                if w.is_active(): w.disconnect(handler); paste()
            handler=win.connect('notify::is-active',active)
            if win.is_active(): win.disconnect(handler); paste()
    app.connect('activate',activate); return app.run([])

if __name__=='__main__':
    os.execv('/usr/bin/python3',['/usr/bin/python3',str(BASE/'ui.py'),'--page','text',*sys.argv[1:]])

