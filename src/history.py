"""Private local transfer journal, shared by the GUI and receiver."""
import os, sqlite3, sys, stat
from contextlib import closing
from pathlib import Path
from datetime import datetime

DB = Path.home()/'.local/state/tailshare/history.sqlite3'

def connect():
    DB.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if DB.parent.is_symlink(): raise OSError('Symbolic history directory refused')
    fd=os.open(DB,os.O_CREAT|os.O_WRONLY|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode): raise OSError('History is not a regular file')
        os.fchmod(fd,0o600)
    finally: os.close(fd)
    c=sqlite3.connect(DB,timeout=5)
    try:
        c.row_factory=sqlite3.Row
        c.execute('''CREATE TABLE IF NOT EXISTS transfers (id INTEGER PRIMARY KEY, ts TEXT NOT NULL,
            direction TEXT NOT NULL, status TEXT NOT NULL, label TEXT NOT NULL, path TEXT,
            target TEXT, size INTEGER, seconds REAL, detail TEXT)''')
    except BaseException:
        c.close()
        raise
    return c

def record(direction,status,label,path=None,target=None,size=None,seconds=None,detail=None):
    try:
        with closing(connect()) as c, c:
            c.execute('INSERT INTO transfers(ts,direction,status,label,path,target,size,seconds,detail) VALUES (?,?,?,?,?,?,?,?,?)',
                      (datetime.now().astimezone().isoformat(timespec='seconds'),direction,status,label,path,target,size,seconds,detail))
    except (OSError,sqlite3.Error) as e:
        print(f'SendSpan journal: {e}',file=sys.stderr,flush=True)

def read_rows(query, parameters=(), *, db=None):
    """Read an existing journal without creating it or taking a writer connection."""
    db = DB if db is None else db
    if db.parent.is_symlink() or db.is_symlink():
        raise OSError('Symbolic history path refused')
    try:
        mode = db.stat().st_mode
    except FileNotFoundError:
        return []
    if not stat.S_ISREG(mode):
        raise OSError('History is not a regular file')
    with closing(sqlite3.connect(db.absolute().as_uri()+'?mode=ro', uri=True, timeout=1)) as c:
        c.row_factory = sqlite3.Row
        try:
            return c.execute(query, parameters).fetchall()
        except sqlite3.OperationalError as error:
            # First writer may have created the file but not yet initialized the table.
            if str(error) == 'no such table: transfers':
                return []
            raise

def entries():
    return read_rows('SELECT * FROM transfers ORDER BY id DESC LIMIT 200')

def clear():
    c=connect()
    try:
        with c: c.execute('DELETE FROM transfers')
    finally: c.close()

