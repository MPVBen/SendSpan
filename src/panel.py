#!/usr/bin/python3
"""Read-only state for SendSpan's GNOME Shell panel; desktop actions are explicit."""
import json, sqlite3, subprocess, sys
from pathlib import Path
from devices import running_devices
from history import DB, read_rows
from sendspan_i18n import tr
from receive_actions import destination, local_file
BASE = Path(__file__).parent
TARGET = Path.home()/'.config/airdrop-maison/target'

def clean(value, limit=90):
    return ''.join(c if c.isprintable() else ' ' for c in str(value))[:limit]

def command(args, timeout=5):
    try:
        p = subprocess.run(args, capture_output=True, text=True, errors='replace', timeout=timeout)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return -1, ''

def recent(db=DB, dest=None):
    try:
        if dest is None: dest=destination()
        rows = read_rows(
            "SELECT id,label,path,size FROM transfers WHERE direction='receive' AND status='ok' "
            "AND path IS NOT NULL ORDER BY id DESC LIMIT 25", db=db)
        result=[]
        for rid,label,path,size in rows:
            if local_file(Path(path),dest) is None: continue
            result.append({'id':rid,'label':clean(label),'size':size})
            if len(result)==3: break
        return result
    except (OSError, sqlite3.Error, ValueError, subprocess.SubprocessError): return []

def inspect_status(include_recent=True, run=command):
    """Use one Tailscale snapshot for both the status summary and device picker."""
    state={'backend':'unknown','phone':'unknown','name':'Samsung','receiver':'unknown','recent':[]}
    devices, error = [], ''
    code, out = run(['/usr/bin/tailscale','status','--json'])
    try:
        if code:
            raise ValueError(tr('État des appareils')+tr(' — code ')+str(code))
        data = json.loads(out)
        state['backend'] = data.get('BackendState','unknown')
        devices = running_devices(data)
        try:
            target = TARGET.read_text().strip()
        except (OSError, UnicodeError):
            target = ''
        peer = next((device for device in devices if device['ip'] == target), None)
        if peer:
            state['phone'] = 'online' if peer['online'] else 'offline'
            state['name'] = clean(peer['name'],45)
        else:
            state['phone'] = 'missing'
    except (ValueError,TypeError,AttributeError) as exc:
        error = str(exc)
    _,out=run(['/usr/bin/systemctl','--user','is-active','taildrop.service'],3)
    state['receiver']=out if out in ('active','inactive','failed','activating','deactivating') else 'unknown'
    if include_recent: state['recent']=recent()
    return state, devices, error

def snapshot(include_recent=True, run=command):
    return inspect_status(include_recent, run)[0]

def show_received(rid):
    rows = read_rows("SELECT path FROM transfers WHERE id=? AND direction='receive' AND status='ok'",
                     (rid,), db=DB)
    row = rows[0] if rows else None
    if not row or not row[0] or local_file(Path(row[0]),destination()) is None:
        return 1
    subprocess.Popen(['/usr/bin/nautilus','--select',row[0]],start_new_session=True)
    return 0

def main():
    args=sys.argv[1:]
    if args in (['status'],['status','--hide-recent']):
        print(json.dumps(snapshot(len(args)==1))); return 0
    if args==['folder']:
        dest=destination(); dest.mkdir(parents=True,exist_ok=True)
        subprocess.Popen(['/usr/bin/nautilus',str(dest)],start_new_session=True); return 0
    if len(args)==2 and args[0]=='show' and args[1].isdigit(): return show_received(int(args[1]))
    return 2
if __name__=='__main__': sys.exit(main())
