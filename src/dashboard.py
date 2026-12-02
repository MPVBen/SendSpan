#!/usr/bin/python3
"""SendSpan dashboard: explicitly initiated transfers and read-only diagnostics."""
from sendspan_i18n import tr
import ipaddress
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

BASE = Path(__file__).parent
FAVORITE = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config')))/'tailshare'/'favorite'
SAMSUNG = Path.home()/'.config/airdrop-maison/target'

def valid_ip(value):
    try:
        ip = ipaddress.ip_address(value)
        return ip.version == 4 and ip in ipaddress.ip_network('100.64.0.0/10')
    except ValueError:
        return False

def preferred(devices, current='', favorite=FAVORITE, samsung=SAMSUNG):
    values = [current]
    for path in (favorite, samsung):
        try: values.append(path.read_text().strip())
        except OSError: pass
    return next((i for value in values for i,d in enumerate(devices) if value == d['ip']), 0)

def save_favorite(value, path=FAVORITE):
    if not valid_ip(value): raise ValueError(tr('Adresse Tailscale invalide.'))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.favorite-')
    try:
        with os.fdopen(fd,'w') as stream: stream.write(value+'\n')
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)

def collect_paths(old, new):
    result=list(old); rejected=0
    for value in new:
        if not value:
            rejected+=1; continue
        p=Path(os.path.abspath(value))
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            rejected+=1; continue
        if str(p) not in result: result.append(str(p))
    return result,rejected

def command(args, timeout=10):
    try:
        result=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',timeout=timeout,check=False)
        return result.returncode, result.stdout.strip()
    except subprocess.TimeoutExpired: return 124,tr('Délai dépassé.')
    except OSError as e: return 127,str(e)

def diagnostic(target='', run=command):
    checks=[(tr('Service Tailscale'),['/usr/bin/systemctl','is-active','tailscaled.service'],5),
            (tr('Réception Taildrop'),['/usr/bin/systemctl','--user','is-active','taildrop.service'],5),
            (tr('État des appareils'),['/usr/bin/tailscale','status'],8),
            (tr('Diagnostic du réseau'),['/usr/bin/tailscale','netcheck'],20)]
    if valid_ip(target): checks.append((tr('Connexion vers ')+target,['/usr/bin/tailscale','ping','--c=3','--timeout=3s',target],14))
    output=[]
    for title,args,timeout in checks:
        code,body=run(args,timeout)
        output.append(f"{title}{tr(' — code ')}{code}\n{body or tr('(aucune sortie)')}")
    return '\n\n'.join(output)

def main():
    import gi
    gi.require_version('Gtk','4.0')
    from gi.repository import Gtk,Gdk,Gio,GLib,GObject
    from devices import discover
    app=Gtk.Application(application_id='io.github.mpvben.sendspan',flags=Gio.ApplicationFlags.NON_UNIQUE)
    def activate(app):
        win=Gtk.ApplicationWindow(application=app,title='SendSpan · Tableau de bord'); win.set_default_size(710,630)
        root=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        for side in ('top','bottom','start','end'): getattr(root,'set_margin_'+side)(16)
        win.set_child(root)
        state={'devices':[],'paths':[],'loading':False,'closed':False}
        win.connect('close-request',lambda *_: (state.update(closed=True),False)[1])
        def label(text): return Gtk.Label(label=text,xalign=0,wrap=True)
        def button(box,text,fn):
            b=Gtk.Button(label=text); b.connect('clicked',lambda *_:fn()); box.append(b); return b
        def spawn(name,*args):
            try:
                subprocess.Popen(['/usr/bin/python3',str(BASE/name),*args],start_new_session=True)
                return True
            except OSError as e:
                info.set_text(str(e)); return False
        head=label('SendSpan'); head.add_css_class('title-1'); root.append(head)
        nav=Gtk.Box(spacing=6); root.append(nav)
        button(nav,tr('Historique'),lambda:spawn('hub.py','--history'))
        button(nav,tr('Texte et liens'),lambda:spawn('share_text.py'))
        def received():
            try:
                folder=subprocess.check_output(['/usr/bin/xdg-user-dir','DOWNLOAD'],text=True,timeout=3).strip()
                subprocess.Popen(['xdg-open',str(Path(folder)/'Taildrop')])
            except (OSError,subprocess.SubprocessError) as e: info.set_text(str(e))
        button(nav,tr('Fichiers reçus'),received)
        root.append(Gtk.Separator())
        root.append(label(tr('Destinataire')))
        dest=Gtk.Box(spacing=6); root.append(dest)
        picker=Gtk.DropDown(); picker.set_hexpand(True); dest.append(picker)
        def selected():
            i=picker.get_selected(); ds=state['devices']; return ds[i]['ip'] if i<len(ds) else ''
        def update_controls(*_):
            enabled=bool(selected()) and not state['loading']
            send.set_sensitive(enabled and bool(state['paths'])); favorite.set_sensitive(enabled)
        def set_fav():
            try: save_favorite(selected()); info.set_text(tr('Favori enregistré pour le tableau de bord.'))
            except (OSError,ValueError) as e: info.set_text(str(e))
        def reset_fav():
            try: FAVORITE.unlink(missing_ok=True); info.set_text(tr('Favori retiré. Le Samsung reste le choix par défaut.')); refresh(True)
            except OSError as e: info.set_text(str(e))
        favorite=button(dest,'★ Favori',set_fav)
        button(dest,tr('Réinitialiser'),reset_fav)
        def refresh(reset=False):
            if state['loading']: return
            old='' if reset else selected(); state['loading']=True; refresh_btn.set_sensitive(False); update_controls(); info.set_text(tr('Recherche des appareils…'))
            def done(devs,error):
                if state['closed']: return False
                state['devices']=devs; state['loading']=False
                picker.set_model(Gtk.StringList.new([f"{d['name']} · {d['os']} · "+(tr('en ligne') if d['online'] else tr('état inconnu/hors ligne')) for d in devs] or ['Aucun appareil']))
                if devs: picker.set_selected(preferred(devs,old))
                picker.set_sensitive(bool(devs)); refresh_btn.set_sensitive(True); update_controls()
                info.set_text(error or (tr('Appareils personnels détectés. État en ligne indicatif.') if devs else tr('Aucun autre appareil personnel détecté.')))
                return False
            def work():
                try: GLib.idle_add(done,discover(),None)
                except Exception as e: GLib.idle_add(done,[],str(e))
            threading.Thread(target=work,daemon=True).start()
        refresh_btn=button(dest,tr('Actualiser'),refresh)
        drop=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8); drop.add_css_class('card')
        for side in ('top','bottom','start','end'): getattr(drop,'set_margin_'+side)(6)
        root.append(drop)
        prompt=label(tr('Dépose ici tes fichiers ou dossiers depuis Nautilus')); prompt.add_css_class('title-3'); drop.append(prompt)
        hint=label(tr('Ils seront ajoutés à la sélection, sans envoi automatique.')); drop.append(hint)
        scroll=Gtk.ScrolledWindow(vexpand=True,min_content_height=180); drop.append(scroll)
        rows=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6); scroll.set_child(rows)
        def render():
            while (child:=rows.get_first_child()) is not None: rows.remove(child)
            if not state['paths']: rows.append(label(tr('Aucun élément sélectionné.')))
            for path in state['paths']:
                row=Gtk.Box(spacing=8); l=label(path); l.set_hexpand(True); l.set_selectable(True); row.append(l)
                def remove(p=path): state['paths'].remove(p); render()
                button(row,tr('Retirer'),remove); rows.append(row)
            count.set_text(f"{len(state['paths'])}{tr(' élément(s) sélectionné(s)')}"); update_controls()
        def add(paths):
            state['paths'],bad=collect_paths(state['paths'],paths); render()
            info.set_text(f'{bad} élément(s) ignoré(s) : non local, lien symbolique ou fichier non pris en charge.' if bad else tr('Sélection mise à jour.'))
        def on_drop(_controller,value,_x,_y):
            files=value.get_files() if hasattr(value,'get_files') else [value]
            add([f.get_path() for f in files]); return True
        if hasattr(Gdk,'FileList'):
            controller=Gtk.DropTarget.new(GObject.TYPE_NONE,Gdk.DragAction.COPY)
            controller.set_gtypes([Gdk.FileList,Gio.File]); controller.connect('drop',on_drop); drop.add_controller(controller)
        else: hint.set_text(tr('Glisser-déposer indisponible sur cette version GTK ; utilise Ajouter.'))
        actions=Gtk.Box(spacing=6); root.append(actions)
        def chooser(folder=False):
            dlg=Gtk.FileChooserNative.new(tr('Ajouter des éléments'),win,Gtk.FileChooserAction.SELECT_FOLDER if folder else Gtk.FileChooserAction.OPEN,tr('Ajouter'),tr('Annuler')); dlg.set_select_multiple(True)
            def response(d,r):
                if r==Gtk.ResponseType.ACCEPT:
                    model=d.get_files(); add([model.get_item(i).get_path() for i in range(model.get_n_items())])
                d.destroy()
            dlg.connect('response',response); dlg.show()
        button(actions,'Ajouter fichiers…',chooser); button(actions,'Ajouter dossiers…',lambda:chooser(True))
        def clear(): state['paths']=[]; render()
        button(actions,tr('Vider'),clear)
        count=label(''); count.set_hexpand(True); actions.append(count)
        def transfer():
            target=selected(); paths=list(state['paths'])
            if state['loading'] or not target or not paths: return
            if spawn('transfer.py','--target',target,'--',*paths):
                state['paths']=[]; render()
                info.set_text(tr('Fenêtre de transfert lancée ; vérifie son résultat. La sélection a été vidée.'))
        send=button(actions,tr('Envoyer'),transfer); send.add_css_class('suggested-action')
        picker.connect('notify::selected',update_controls)
        root.append(Gtk.Separator()); info=label(''); root.append(info)
        def diagnose():
            target=selected(); dw=Gtk.Window(title=tr('SendSpan · Diagnostic réseau'),transient_for=win); dw.set_default_size(680,500)
            col=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
            for side in ('top','bottom','start','end'): getattr(col,'set_margin_'+side)(12)
            dw.set_child(col); col.append(label(tr('Test à la demande : état des services, UDP, relais et connexion au destinataire. Le rapport peut contenir des IP et noms privés.')))
            sc=Gtk.ScrolledWindow(vexpand=True); col.append(sc); view=Gtk.TextView(editable=False,monospace=True,wrap_mode=Gtk.WrapMode.WORD_CHAR); sc.set_child(view)
            buf=view.get_buffer(); buf.set_text(tr('Diagnostic en cours…')); tools=Gtk.Box(spacing=8); col.append(tools)
            copy=button(tools,tr('Copier le rapport'),lambda:dw.get_clipboard().set(buf.get_text(buf.get_start_iter(),buf.get_end_iter(),True))); copy.set_sensitive(False)
            button(tools,'Fermer',dw.close); alive={'open':True}
            dw.connect('close-request',lambda *_:(alive.update(open=False),False)[1])
            def done(report):
                if alive['open']: buf.set_text(report); copy.set_sensitive(True)
                return False
            dw.present(); threading.Thread(target=lambda:GLib.idle_add(done,diagnostic(target)),daemon=True).start()
        button(root,tr('Diagnostic réseau…'),diagnose)
        render(); win.present(); refresh()
    app.connect('activate',activate); return app.run([])

if __name__=='__main__':
    os.execv('/usr/bin/python3',['/usr/bin/python3',str(BASE/'ui.py'),'--page','home'])

