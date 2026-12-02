#!/usr/bin/python3
"""Taildrop receiver with conservative verbose-output parsing."""
from sendspan_i18n import tr
import re
import subprocess
import sys
from history import record
from receive_actions import destination, local_file, notify_batch

WRITTEN=re.compile(r'wrote (.*) \((\d+) bytes\)')
MOVED=re.compile(r'moved (\d+)/(\d+) files')

def parse_written(line,dest):
    match=WRITTEN.fullmatch(line)
    if not match: return None
    content,n=match.groups()
    marker=' as '+str(dest)+'/'
    if content.count(marker)!=1: return None
    original,name=content.split(marker,1)
    if not original or not name or '/' in original or '/' in name or any(ord(c)<32 or ord(c)==127 for c in original+name): return None
    path=dest/name
    s=local_file(path,dest)
    size=int(n)
    if s is None or s.st_size!=size: return None
    return path,size

class Journal:
    def __init__(self, dest, write=record, notify=notify_batch):
        self.dest = dest
        self.write = write
        self.notify = notify
        self.count = 0
        self.single_file = None

    def feed(self, line):
        prefix = 'waiting for file...'
        while line.startswith(prefix):
            line = line.removeprefix(prefix)
        item = parse_written(line, self.dest)
        if item:
            path, size = item
            self.write('receive', 'ok', path.name, path=str(path), size=size,
                       detail=tr('Fichier écrit localement par Taildrop.'))
            self.count += 1
            self.single_file = item if self.count == 1 else None
            return
        match = MOVED.fullmatch(line)
        if match:
            self.finish_batch(int(match[1]))

    def finish_batch(self, moved=0):
        known = self.count
        total = max(known, moved)
        item = self.single_file if total == 1 else None
        self.count = 0
        self.single_file = None
        unknown = moved - known
        if unknown > 0:
            self.write('receive', 'ok', f"{unknown}{tr(' fichier(s) reçu(s)')}",
                       detail=tr('Lot Taildrop confirmé ; détail individuel indisponible.'))
        if total:
            self.notify(item, total, self.dest)

def main():
    dest=destination(); dest.mkdir(parents=True,exist_ok=True)
    journal=Journal(dest)
    with subprocess.Popen(['/usr/bin/tailscale','file','get','--loop','--verbose','--conflict=rename',str(dest)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',bufsize=1) as proc:
        for line in proc.stdout:
            clean=line.rstrip('\r\n')
            print(clean,flush=True)
            try: journal.feed(clean)
            except Exception as e: print(f'SendSpan : journal/notification : {e}',file=sys.stderr,flush=True)
        journal.finish_batch()
        return proc.wait()

if __name__=='__main__': sys.exit(main())

