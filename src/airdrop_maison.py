import importlib.util
from pathlib import Path
import gi

# Load our catalog without changing the import path of unrelated Nautilus extensions.
_catalog=Path.home()/'.local/libexec/airdrop-maison/sendspan_i18n.py'
_spec=importlib.util.spec_from_file_location('tailshare_nautilus_i18n',_catalog)
_i18n=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_i18n)
tr=_i18n.tr
try:
    gi.require_version('Nautilus','4.1')
except ValueError:
    gi.require_version('Nautilus','4.0')
from gi.repository import Nautilus, GObject, Gio

class AirDropMaison(GObject.GObject, Nautilus.MenuProvider):
    def get_file_items(self, files):
        paths=[]
        for file in files:
            location=file.get_location()
            path=location.get_path() if location else None
            if path is None: return []
            paths.append(path)
        if not paths: return []
        item=Nautilus.MenuItem(name='AirDropMaison::Send',label=tr('Envoyer vers mon Samsung'),
                               tip=tr('SendSpan : transférer les fichiers et dossiers via Tailscale'),icon='document-send')
        item.connect('activate',self.send,paths)
        other=Nautilus.MenuItem(name='AirDropMaison::Choose',label=tr('Envoyer avec SendSpan…'),tip=tr('Choisir un appareil Tailscale personnel'),icon='document-send')
        other.connect('activate',self.choose,paths)
        result=[item,other]
        if len(paths)==1 and Path(paths[0]).is_file() and Path(paths[0]).suffix.lower() in ('.txt','.url','.webloc','.md','.log'):
            text=Nautilus.MenuItem(name='AirDropMaison::Text',label=tr('Ouvrir dans SendSpan (texte)'),tip=tr('Lire et copier le texte sans l’exécuter'),icon='text-x-generic')
            text.connect('activate',self.open_text,paths[0]); result.append(text)
        return result
    def open_text(self,item,path):
        script=Path.home()/'.local/libexec/airdrop-maison/share_text.py'
        Gio.Subprocess.new(['/usr/bin/python3',str(script),'--open',path],Gio.SubprocessFlags.NONE)
    def send(self,item,paths):
        script=Path.home()/'.local/libexec/airdrop-maison/transfer.py'
        Gio.Subprocess.new(['/usr/bin/python3',str(script),*paths],Gio.SubprocessFlags.NONE)
    def choose(self,item,paths):
        script=Path.home()/'.local/libexec/airdrop-maison/hub.py'
        Gio.Subprocess.new(['/usr/bin/python3',str(script),'--choose',*paths],Gio.SubprocessFlags.NONE)

