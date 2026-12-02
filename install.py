#!/usr/bin/python3
"""One-step per-user SendSpan installation, with managed-file rollback."""
import argparse, fcntl, hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from src.sendspan_meta import APP_ID, PANEL_FILES, PYTHON_FILES, VERSION, panel_metadata

ROOT=Path(__file__).resolve().parent
UUID='tailshare-panel@tailshare.local'
SERVICE='taildrop.service'
LEGACY_APP_ID='io.github.tailshare.Desktop'

def run(*args, check=True):
    return subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=check, timeout=30)

def sysctl(*args, check=True):
    return run('systemctl','--user',*args,check=check)

def digest(content):
    return hashlib.sha256(content).hexdigest()

def atomic(path, content, mode=0o644):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.tailshare-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(content)
        os.chmod(name,mode); os.replace(name,path)
    finally: Path(name).unlink(missing_ok=True)

def desktop_exec(script):
    escapes = {'\\': r'\\\\', '"': r'\\"', '$': r'\\$', '`': r'\\`',
               '%': '%%', '\n': r'\n', '\r': r'\r', '\t': r'\t'}
    escaped = str(script).translate(str.maketrans(escapes))
    return f'/usr/bin/python3 "{escaped}"'

def desktop(name,script,icon):
    localized='Name[en]=SendSpan – Text and links\n' if script.name=='share_text.py' else ''
    return f'[Desktop Entry]\nType=Application\nName={name}\n{localized}Exec={desktop_exec(script)}\nIcon={icon}\nTerminal=false\nCategories=Network;\n'.encode()

def application_launcher(base):
    entry = ROOT/'packaging'/f'{APP_ID}.desktop'
    if ROOT == Path('/usr/share/sendspan'):
        return entry.read_bytes()
    return entry.read_text().replace('Exec=sendspan\n',f'Exec={desktop_exec(base/"ui.py")}\n').encode()

def brand_asset():
    """Use the bundled logo; never replace the approved glyph with a theme icon."""
    return (ROOT/'assets/sendspan.svg').read_bytes()

class Installer:
    def __init__(self,home=None,data=None):
        self.home=Path(home or Path.home()); self.data=Path(data or os.environ.get('XDG_DATA_HOME',self.home/'.local/share'))
        self.base=self.home/'.local/libexec/airdrop-maison'; self.target=self.home/'.config/airdrop-maison/target'
        self.unit=self.home/'.config/systemd/user'/SERVICE
        self.dropin=self.unit.parent/(SERVICE+'.d')/'airdrop-maison.conf'
        self.ext=self.data/'gnome-shell/extensions'/UUID
        self.backup=self.home/'.local/state/tailshare/backup-v1.9'
        self.manifest=self.backup/'manifest.json'
        self.pending=self.backup.parent/'pending-upgrade'
    def preflight(self,panel):
        for c in ('tailscale','notify-send','nautilus','xdg-user-dir','xdg-open','systemctl'):
            if not shutil.which(c): raise RuntimeError(f'Commande manquante : {c}')
        import gi
        try: gi.require_version('Nautilus','4.1')
        except ValueError: gi.require_version('Nautilus','4.0')
        gi.require_version('Gtk','4.0')
        gi.require_version('Adw','1')
        from gi.repository import Gtk,Nautilus,Adw
        if not hasattr(Adw,'OverlaySplitView'): raise RuntimeError('Libadwaita 1.4 ou plus récent requis.')
        if panel:
            for c in ('gnome-shell','gnome-extensions','glib-compile-schemas'):
                if not shutil.which(c): raise RuntimeError(f'Commande manquante : {c} (ou utilise --no-panel)')
            if run('gnome-shell','--version').stdout.split()[2].split('.')[0]!='50': raise RuntimeError('Le panneau cible GNOME 50 ; utilise --no-panel sur une autre version.')
    def resolve(self,needle):
        if needle is None and self.target.is_file(): return self.target.read_text().strip()
        if not needle: raise RuntimeError('Nouvelle installation : indique --target NOM-OU-IP-DU-SAMSUNG.')
        d=json.loads(run('tailscale','status','--json').stdout); owner=d.get('Self',{}).get('UserID'); matches=[]
        if not owner or d.get('BackendState')!='Running': raise RuntimeError('Connecte Tailscale avant l’installation.')
        sys.path.insert(0,str(ROOT/'src'))
        from devices import parse_devices
        for p in parse_devices(d):
            if p['os'].lower()=='android' and needle.casefold() in (p['ip'],p['name'].casefold()): matches.append(p['ip'])
        if len(matches)!=1: raise RuntimeError('Samsung non identifié de manière unique ; utilise son IP Tailscale.')
        return matches[0]
    def receiver_state(self):
        existing=sysctl('cat',SERVICE,check=False).returncode==0
        active=sysctl('is-active','--quiet',SERVICE,check=False).returncode==0
        if existing:
            start=sysctl('show','-p','ExecStart','--value',SERVICE).stdout
            if str(self.base/'receive.py') not in start:
                raise RuntimeError('Un service taildrop.service non géré existe déjà. Aucun remplacement automatique.')
        return existing,active

    def integration_files(self,panel,stage):
        files={}
        for name in PYTHON_FILES:
            dest = self.data/'nautilus-python/extensions'/name if name == 'airdrop_maison.py' else self.base/name
            files[dest] = ((ROOT/'src'/name).read_bytes(), 0o644)
        applications=self.data/'applications'
        launcher=application_launcher(self.base)
        files[applications/f'{APP_ID}.desktop']=(launcher,0o644)
        files[applications/'sendspan-text.desktop']=(desktop('SendSpan – Texte et liens',self.base/'share_text.py','edit-paste'),0o644)
        files[self.data/f'icons/hicolor/scalable/apps/{APP_ID}.svg']=(brand_asset(),0o644)
        if panel:
            if self.ext.exists() and not (self.ext/'.tailshare-owned').is_file(): raise RuntimeError('Extension GNOME existante non reconnue.')
            staging = stage/'panel'
            schemas = staging/'schemas'
            schemas.mkdir(parents=True)
            for name in PANEL_FILES:
                shutil.copyfile(ROOT/'panel'/name, staging/name)
            run('glib-compile-schemas','--strict',str(schemas))
            (staging/'.tailshare-owned').touch()
            for p in sorted(staging.rglob('*')):
                if p.is_file():
                    content = p.read_bytes()
                    if p == staging/'metadata.json':
                        content = panel_metadata(content)
                    files[self.ext/p.relative_to(staging)]=(content,0o644)
        return files

    def check_path(self,p):
        if p.is_symlink() or (p.exists() and not p.is_file()):
            raise RuntimeError(f'Chemin inattendu : {p}')
        for parent in p.parents:
            if parent in (self.home,self.data):
                break
            if parent.is_symlink():
                raise RuntimeError(f'Dossier symbolique non pris en charge : {parent}')

    def plan(self,target,panel,stage):
        existing,active=self.receiver_state()
        files=self.integration_files(panel,stage)
        canonical=self.data/'applications'/f'{APP_ID}.desktop'
        if canonical.exists():
            raise RuntimeError(f'Lanceur existant non géré : {canonical}')
        files[self.target]=((target+'\n').encode(),0o600)
        if existing and self.dropin.is_file():
            expected=b'[Service]\nExecStart=\nExecStart=/usr/bin/python3 "%h/.local/libexec/airdrop-maison/receive.py"\n'
            if self.dropin.read_bytes()==expected: files[self.dropin]=(expected,0o644)
        if not existing:
            if self.unit.exists() or self.dropin.exists(): raise RuntimeError('Fichiers de service préexistants mais non reconnus ; arrêt.')
            files[self.unit]=(b'[Unit]\nDescription=SendSpan automatic receiver\n[Service]\nType=simple\nExecStart=/usr/bin/python3 "%h/.local/libexec/airdrop-maison/receive.py"\nRestart=always\nRestartSec=5\n[Install]\nWantedBy=default.target\n',0o644)
        for p in files:
            self.check_path(p)
        return files,existing,active

    def snapshot(self,files,existing,active):
        if self.backup.exists(): raise RuntimeError('Sauvegarde v1.9 déjà présente. Pour réinstaller, restaure d’abord la version précédente.')
        self.backup.parent.mkdir(parents=True,exist_ok=True)
        stage=Path(tempfile.mkdtemp(prefix='.backup-v19-',dir=self.backup.parent))
        try:
            rows=[]
            for i,p in enumerate(files):
                had=p.exists(); entry={'path':str(p),'existed':had,'slot':str(i),'mode':p.stat().st_mode&0o777 if had else None,'installed_sha256':hashlib.sha256(files[p][0]).hexdigest()}; rows.append(entry)
                if had: shutil.copyfile(p,stage/str(i))
            (stage/'manifest.json').write_text(json.dumps({'files':rows,'existing':existing,'active':active},indent=2))
            stage.rename(self.backup)
        finally:
            if stage.exists(): shutil.rmtree(stage)
    def restore(self, *, check_installed=True):
        self.check_path(self.manifest)
        if not self.manifest.is_file(): raise RuntimeError('Sauvegarde v1.9 introuvable.')
        m=json.loads(self.manifest.read_text())
        for row in m['files']:
            path = Path(row['path'])
            if path == self.target:
                self.check_path(path)
            else:
                self.check_integration_path(path)
                if check_installed:
                    current = digest(path.read_bytes()) if path.exists() else None
                    if current != row['installed_sha256']:
                        raise RuntimeError(f'Fichier modifié depuis l’installation : {path}.')
            if row['existed']:
                slot = row['slot']
                if not slot.isascii() or not slot.isdigit():
                    raise RuntimeError('Sauvegarde SendSpan invalide.')
                self.check_path(self.backup/slot)
                if not (self.backup/slot).is_file():
                    raise RuntimeError(f'Sauvegarde manquante pour : {path}.')
        panel_created=any(Path(r['path'])==self.ext/'metadata.json' and not r['existed'] for r in m['files'])
        if panel_created and shutil.which('gnome-extensions'):
            run('gnome-extensions','disable',UUID,check=False)
        sysctl('stop',SERVICE,check=False)
        if not m['existing']: sysctl('disable',SERVICE,check=False)
        for row in m['files']:
            p=Path(row['path'])
            if row['existed']: atomic(p,(self.backup/row['slot']).read_bytes(),row['mode'])
            else: p.unlink(missing_ok=True)
        sysctl('daemon-reload')
        if m['active']: sysctl('start',SERVICE)
        # Remove empty panel directories created by a fresh install, never unrelated content.
        for p in (self.ext/'schemas',self.ext):
            try: p.rmdir()
            except OSError: pass
        shutil.rmtree(self.backup)
    def uninstall(self):
        """Remove exactly the managed v1.9 files; preserve data and legacy service file."""
        if not self.manifest.is_file(): raise RuntimeError('No v1.9 installation manifest. Use the previous installer to manage older versions.')
        m=json.loads(self.manifest.read_text()); paths=[]; changed=[]
        for row in m['files']:
            p=Path(row['path'])
            if p==self.target: continue  # preserve phone configuration
            if p.is_symlink() or any(q.is_symlink() for q in p.parents if q not in (self.home,self.data)):
                changed.append(str(p)); continue
            if not p.exists(): continue
            if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=row.get('installed_sha256'):
                changed.append(str(p)); continue
            paths.append(p)
        if changed: raise RuntimeError('Modified files not removed; review first: '+', '.join(changed))
        if sysctl('cat',SERVICE,check=False).returncode==0:
            start=sysctl('show','-p','ExecStart','--value',SERVICE).stdout
            if str(self.base/'receive.py') not in start: raise RuntimeError('Receiver has been changed; refusing to remove it.')
            if self.dropin.exists() and self.dropin not in paths: raise RuntimeError('Custom receiver override; refusing automatic uninstall.')
            if self.unit.exists() and self.unit not in paths:
                # Legacy installations have a pre-existing, plain taildrop service + our drop-in.
                if self.dropin not in paths: raise RuntimeError('Custom receiver unit; refusing automatic uninstall.')
            sysctl('stop',SERVICE); sysctl('disable',SERVICE,check=False)
        if self.ext/'metadata.json' in paths and shutil.which('gnome-extensions'):
            run('gnome-extensions','disable',UUID,check=False)
        for p in paths: p.unlink(missing_ok=True)
        sysctl('daemon-reload')
        for p in (self.ext/'schemas',self.ext,self.dropin.parent,self.base):
            try:p.rmdir()
            except OSError:pass
        shutil.rmtree(self.backup)
        print('SendSpan integrations removed. Files, history, preferences, Tailscale and any original receiver unit preserved.')
    def update(self):
        """Refresh all managed copies, retaining the original migration backup."""
        self.check_path(self.manifest)
        self.check_state_path(self.pending)
        if self.pending.exists():
            self.recover_update()
        if not self.manifest.is_file():
            raise RuntimeError('Installation personnelle v1.9 introuvable ; utilise sendspan setup.')
        original = self.manifest.read_bytes()
        manifest = json.loads(original)
        rows = {Path(row['path']): row for row in manifest['files']}
        if len(rows) != len(manifest['files']):
            raise RuntimeError('Manifeste SendSpan invalide.')
        had_panel = self.ext/'metadata.json' in rows
        with tempfile.TemporaryDirectory() as tmp:
            files = self.integration_files(had_panel, Path(tmp))

        changes = {}
        for path in sorted(rows.keys() | files.keys()):
            if path == self.target:
                continue
            self.check_integration_path(path)
            row = rows.get(path)
            old = path.read_bytes() if path.exists() else None
            previous_hash = row.get('installed_sha256') if row else None
            if (old is not None and digest(old) != previous_hash) or (
                old is None and previous_hash is not None
            ):
                raise RuntimeError(f'Fichier absent, modifié ou non géré : {path}.')
            if path in (self.unit, self.dropin):
                continue
            new, mode = files.get(path, (None, None))
            if old == new:
                continue
            if row is None:
                row = {'path': str(path), 'existed': False, 'mode': None}
                manifest['files'].append(row)
            row['installed_sha256'] = digest(new) if new is not None else None
            old_mode = path.stat().st_mode & 0o777 if old is not None else None
            changes[path] = old, new, old_mode, mode

        if not changes:
            print('Les intégrations SendSpan sont à jour.')
            return

        restart = False
        if any(path.parent == self.base for path in changes):
            _, restart = self.receiver_state()
        # Persist the previous state before stopping the service or replacing any file.
        with tempfile.TemporaryDirectory(prefix='.upgrade-', dir=self.backup.parent) as tmp:
            stage = Path(tmp)/'pending'
            stage.mkdir(mode=0o700)
            journal = {'restart': restart, 'files': []}
            for slot, (path, (old, new, old_mode, _)) in enumerate(changes.items()):
                if old is not None:
                    (stage/str(slot)).write_bytes(old)
                journal['files'].append({
                    'path': str(path), 'slot': str(slot), 'mode': old_mode,
                    'new_sha256': digest(new) if new is not None else None,
                })
            (stage/'manifest.before').write_bytes(original)
            (stage/'journal.json').write_text(json.dumps(journal))
            stage.rename(self.pending)
            try:
                if restart:
                    sysctl('stop', SERVICE)
                for path, (_, new, old_mode, mode) in changes.items():
                    if new is None:
                        path.unlink()
                    else:
                        atomic(path, new, mode if old_mode is None else old_mode)
                atomic(self.manifest, json.dumps(manifest, indent=2).encode(), 0o600)
                if restart:
                    sysctl('start', SERVICE)
                    sysctl('is-active', '--quiet', SERVICE)
                self.pending.rename(Path(tmp)/'completed')
            except BaseException:
                self.recover_update()
                raise
        print('Intégrations SendSpan actualisées. Relance Nautilus et ta session GNOME si nécessaire.')

    def check_state_path(self, path):
        # The pending path is a directory. The regular-file checks apply to its contents.
        if path.is_symlink() or any(parent.is_symlink() for parent in path.parents
                                   if parent not in (self.home, self.data)):
            raise RuntimeError(f'Chemin de sauvegarde symbolique : {path}')

    def check_integration_path(self, path):
        applications = {'sendspan-text.desktop', f'{APP_ID}.desktop',
                        'tailshare.desktop', 'tailshare-text.desktop', f'{LEGACY_APP_ID}.desktop'}
        icons = {f'{APP_ID}.svg', f'{LEGACY_APP_ID}.svg'}
        allowed = (
            (path.parent == self.base and path.suffix == '.py')
            or path.is_relative_to(self.ext)
            or path in (self.unit, self.dropin, self.data/'nautilus-python/extensions/airdrop_maison.py')
            or (path.parent == self.data/'applications' and path.name in applications)
            or (path.parent == self.data/'icons/hicolor/scalable/apps' and path.name in icons)
        )
        if not allowed or '..' in path.parts:
            raise RuntimeError(f'Chemin hors des intégrations SendSpan : {path}')
        self.check_path(path)

    def recover_update(self):
        journal = self.pending/'journal.json'
        previous_manifest = self.pending/'manifest.before'
        for path in (journal, previous_manifest):
            self.check_path(path)
        state = json.loads(journal.read_text())
        changes = []
        for row in state['files']:
            path = Path(row['path'])
            self.check_integration_path(path)
            slot = self.pending/row['slot']
            self.check_path(slot)
            old = slot.read_bytes() if row['mode'] is not None else None
            current = path.read_bytes() if path.exists() else None
            if current == old:
                continue
            current_hash = digest(current) if current is not None else None
            if current_hash != row['new_sha256']:
                raise RuntimeError(f'Fichier modifié pendant la mise à jour : {path}.')
            changes.append((path, old, row['mode']))
        if state['restart']:
            sysctl('stop', SERVICE)
        for path, old, mode in changes:
            if old is None:
                path.unlink()
            else:
                atomic(path, old, mode)
        original = previous_manifest.read_bytes()
        if self.manifest.read_bytes() != original:
            atomic(self.manifest, original, 0o600)
        if state['restart']:
            sysctl('start', SERVICE)
            sysctl('is-active', '--quiet', SERVICE)
        with tempfile.TemporaryDirectory(prefix='.recovery-', dir=self.backup.parent) as tmp:
            self.pending.rename(Path(tmp)/'completed')

    def install(self,needle=None,panel=True,defer_target=False):
        self.preflight(panel)
        if defer_target and (needle is not None or self.target.exists()): raise RuntimeError('--defer-target est réservé à une installation sans téléphone configuré.')
        target='' if defer_target else self.resolve(needle)
        import ipaddress
        if not defer_target and ipaddress.ip_address(target) not in ipaddress.ip_network('100.64.0.0/10'): raise RuntimeError('Adresse Tailscale invalide.')
        with tempfile.TemporaryDirectory() as tmp:
            files,existing,active=self.plan(target,panel,Path(tmp))
            self.snapshot(files,existing,active)
            try:
                if active: sysctl('stop',SERVICE)
                for p,(content,mode) in files.items(): atomic(p,content,mode)
                sysctl('daemon-reload')
                if not existing: sysctl('enable','--now',SERVICE)
                elif active: sysctl('start',SERVICE)
                if active or not existing: sysctl('is-active','--quiet',SERVICE)
            except BaseException:
                print('Installation interrompue ; restauration automatique.',file=sys.stderr)
                self.restore(check_installed=False); raise
        print(f'SendSpan {VERSION} installé. Historique et fichiers conservés.')
        if existing and not active: print('Le récepteur était inactif ; son état est conservé.')
        print('Relance Nautilus. Pour le panneau GNOME : reconnecte ta session si nécessaire.')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--target'); p.add_argument('--defer-target',action='store_true'); p.add_argument('--no-panel',action='store_true'); group=p.add_mutually_exclusive_group(); group.add_argument('--rollback',action='store_true'); group.add_argument('--uninstall',action='store_true'); group.add_argument('--update', '--update-ui', dest='update', action='store_true'); a=p.parse_args()
    if os.geteuid()==0: p.error('Ne pas utiliser sudo.')
    try:
        obj=Installer()
        lock_path = obj.backup.parent/'install.lock'
        obj.check_path(lock_path)
        obj.backup.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        fd = os.open(lock_path, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if not a.update and (obj.pending.exists() or obj.pending.is_symlink()):
                raise RuntimeError('Mise à jour interrompue ; relance sendspan update.')
            if a.rollback: obj.restore(); print('Version précédente restaurée. Relance Nautilus et ta session si nécessaire.')
            elif a.uninstall: obj.uninstall()
            elif a.update: obj.update()
            else: obj.install(a.target,not a.no_panel,a.defer_target)
    except (OSError,ValueError,RuntimeError,ImportError,subprocess.SubprocessError) as e:
        print(f'SendSpan : {e}',file=sys.stderr); return 1
    return 0
if __name__=='__main__': sys.exit(main())
