#!/usr/bin/python3
from sendspan_meta import APP_ID
from sendspan_i18n import tr
import os, subprocess, sys, threading
from pathlib import Path
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk, Gio, GLib
from history import entries, clear
from devices import discover
BASE=Path(__file__).parent

def launch(target,paths):
    subprocess.Popen(['/usr/bin/python3',str(BASE/'transfer.py'),'--target',target,'--',*paths],start_new_session=True)

def sizefmt(n):
    if n is None: return '—'
    for unit in ('o','Kio','Mio','Gio','Tio'):
        if n<1024 or unit=='Tio': return f'{n:.1f} {unit}'
        n/=1024

def label(s): return Gtk.Label(label=s,xalign=0,wrap=True,selectable=True)

def button(box,text,action):
    b=Gtk.Button(label=text); b.connect('clicked',lambda *_:action()); box.append(b); return b

def main():
    if sys.argv[1:2]!=['--choose']:
        page='history' if sys.argv[1:2]==['--history'] else 'home'
        os.execv('/usr/bin/python3',['/usr/bin/python3',str(BASE/'ui.py'),'--page',page])
    choose=sys.argv[1:2]==['--choose']
    paths=sys.argv[2:] if choose else []
    GLib.set_prgname(APP_ID)
    app=Gtk.Application(application_id=APP_ID,flags=Gio.ApplicationFlags.NON_UNIQUE)
    def activate(app):
        win=Gtk.ApplicationWindow(application=app,title='SendSpan · '+(tr('Destinataire') if choose else tr('Historique')))
        win.set_default_size(620,520)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        for side in ('top','bottom','start','end'): getattr(box,'set_margin_'+side)(16)
        win.set_child(box)
        title=label(tr('Choisir un appareil') if choose else tr('Historique des transferts')); title.add_css_class('title-2'); box.append(title)
        info=label(''); box.append(info)
        controls=Gtk.Box(spacing=8); box.append(controls)
        scroll=Gtk.ScrolledWindow(vexpand=True); box.append(scroll)
        rows=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10); scroll.set_child(rows)
        def empty():
            while (child:=rows.get_first_child()) is not None: rows.remove(child)
        if choose:
            def show(devs,error):
                empty(); refresh.set_sensitive(True)
                info.set_text(error or (tr('Appareils personnels détectés. L’état en ligne est indicatif.') if devs else tr('Aucun autre appareil personnel détecté.')))
                for d in devs:
                    b=Gtk.Button(label=f"{d['name']} · {d['os']} · {d['ip']} · "+(tr('en ligne') if d['online'] else tr('hors ligne ou inconnu')))
                    def picked(_b,ip=d['ip']):
                        try: launch(ip,paths); win.close()
                        except OSError as e: info.set_text(str(e))
                    b.connect('clicked',picked); rows.append(b)
                return False
            def load():
                refresh.set_sensitive(False); info.set_text(tr('Recherche des appareils…')); empty()
                def work():
                    try: GLib.idle_add(show,discover(),None)
                    except Exception as e: GLib.idle_add(show,[],str(e))
                threading.Thread(target=work,daemon=True).start()
            refresh=button(controls,tr('Actualiser'),load)
            button(controls,tr('Annuler'),win.close); load()
        else:
            def load():
                empty()
                try: data=entries()
                except Exception as e: info.set_text(str(e)); return
                info.set_text(f"{len(data)}{tr(' entrée(s) affichée(s), 200 dernières au maximum. Journal local depuis la v1.2.')}")
                if not data: rows.append(label(tr('Aucun transfert enregistré.')))
                for r in data:
                    row=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4)
                    state={'ok':tr('Confirmé'),'error':tr('Échec'),'cancel':tr('Annulé')}.get(r['status'],r['status'])
                    head=label((tr('↑ Envoi') if r['direction']=='send' else tr('↓ Réception'))+' · '+state+' · '+r['label']); head.add_css_class('heading'); row.append(head)
                    details=[r['ts'].replace('T',' ')]
                    if r['target']: details.append(r['target'])
                    if r['size'] is not None: details.append(sizefmt(r['size']))
                    if r['seconds'] is not None: details.append(f"{r['seconds']:.1f} s")
                    row.append(label(' · '.join(details)))
                    if r['detail']: row.append(label(r['detail'][:400]))
                    if r['direction']=='send' and r['path'] and r['target'] and Path(r['path']).exists():
                        actions=Gtk.Box(spacing=8); row.append(actions)
                        def again(path=r['path'],target=r['target']):
                            # Ask explicitly before any repeat. Current file contents are sent.
                            dialog=Gtk.MessageDialog(transient_for=win,modal=True,buttons=Gtk.ButtonsType.OK_CANCEL,text=tr('Renvoyer le fichier ou dossier actuel ?'),secondary_text=path+' → '+target)
                            def response(d,response):
                                d.destroy()
                                if response==Gtk.ResponseType.OK:
                                    try: launch(target,[path])
                                    except OSError as e: info.set_text(str(e))
                            dialog.connect('response',response); dialog.present()
                        button(actions,tr('Renvoyer…'),again)
                    # SendSpan v1.5: detailed receive history actions.
                    if r['direction']=='receive' and r['path']:
                        from receive_actions import destination, local_file, can_open, act
                        path=Path(r['path'])
                        try: drop=destination()
                        except Exception: drop=None
                        if drop is not None and local_file(path,drop):
                            receive_buttons=Gtk.Box(spacing=8); row.append(receive_buttons)
                            def perform(action,p=path,d=drop):
                                try: act(action,p,d)
                                except Exception as e: info.set_text(str(e))
                            button(receive_buttons,tr('Afficher'),lambda f=perform:f('show'))
                            if can_open(path,drop): button(receive_buttons,tr('Ouvrir'),lambda f=perform:f('open'))
                            button(receive_buttons,tr('Copier le chemin'),lambda p=path:win.get_clipboard().set(str(p)))
                    rows.append(row); rows.append(Gtk.Separator())
            def open_drop():
                try:
                    p=subprocess.check_output(['/usr/bin/xdg-user-dir','DOWNLOAD'],text=True,timeout=3).strip()
                    subprocess.Popen(['xdg-open',str(Path(p)/'Taildrop')])
                except Exception as e: info.set_text(str(e))
            def erase():
                d=Gtk.MessageDialog(transient_for=win,modal=True,buttons=Gtk.ButtonsType.OK_CANCEL,text=tr('Effacer tout l’historique local ?'),secondary_text=tr('Les fichiers envoyés et reçus ne seront pas supprimés.'))
                def response(d,r):
                    d.destroy()
                    if r==Gtk.ResponseType.OK:
                        try: clear(); load()
                        except Exception as e: info.set_text(str(e))
                d.connect('response',response); d.present()
            button(controls,tr('Texte et liens'),lambda: subprocess.Popen(['/usr/bin/python3',str(BASE/'share_text.py')],start_new_session=True))
            button(controls,tr('Actualiser'),load); button(controls,tr('Fichiers reçus'),open_drop); button(controls,tr('Effacer…'),erase); load()
        win.present()
    app.connect('activate',activate)
    return app.run([])

if __name__=='__main__': sys.exit(main())

