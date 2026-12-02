import sys, tempfile, unittest, threading, zipfile, subprocess, json, os, shutil
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT)]
import devices, history, transfer, receive, panel, dashboard, share_text, install

class Logic(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.p=Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
    def test_devices(self):
        data={'Self':{'UserID':1},'Peer':{'a':{'UserID':1,'HostName':'phone','TailscaleIPs':['100.100.1.1'],'OS':'android','Online':True},'b':{'UserID':2,'TailscaleIPs':['100.100.1.2']},'c':{'UserID':1,'Tags':['tag:test'],'TailscaleIPs':['100.100.1.3']}}}
        self.assertEqual([x['ip'] for x in devices.parse_devices(data)],['100.100.1.1'])
    def test_history(self):
        with patch.object(history,'DB',self.p/'db'):
            history.record('receive','ok','é.jpg',size=123)
            self.assertEqual(history.entries()[0]['label'],'é.jpg')
            self.assertEqual((self.p/'db').stat().st_mode&0o777,0o600)
            history.clear(); self.assertEqual(history.entries(),[])
    def test_zip(self):
        d=self.p/'docs'; d.mkdir(); (d/'empty').mkdir(); (d/'é.bin').write_bytes(b'\x00\xff')
        z=self.p/'out.zip'; transfer.make_zip(d,z,threading.Event())
        with zipfile.ZipFile(z) as f:
            self.assertEqual(f.read('docs/é.bin'),b'\x00\xff'); self.assertIn('docs/empty/',f.namelist())
    def test_zip_symlink(self):
        d=self.p/'docs'; d.mkdir(); (d/'link').symlink_to('/etc/passwd')
        with self.assertRaises(ValueError): transfer.make_zip(d,self.p/'out.zip',threading.Event())
    def test_cancel(self):
        e=threading.Event(); e.set()
        with self.assertRaises(transfer.Cancelled): transfer.check(e)
    def test_progress(self):
        self.assertEqual(transfer.parse_progress(' 45.5% ETA 00:01:00'),.455)
        self.assertIsNone(transfer.parse_progress('unknown'))
    def test_real_pty_fake_client(self):
        fake=self.p/'fake-tailscale'; fake.write_text('#!/bin/sh\nprintf "45%% ETA 00:01:00\\r100%% ETA 00:00:00\\n"\n'); fake.chmod(0o700)
        f=self.p/'photo.jpg'; f.write_bytes(b'original'); progress=[]
        transfer.send_file(f,'100.100.1.1',threading.Event(),lambda a,b:progress.append(a),str(fake))
        self.assertIn(.45,progress); self.assertIn(1.,progress); self.assertEqual(f.read_bytes(),b'original')
    def test_pty_cancellation_reaps_the_mock_client(self):
        fake = self.p/'fake-tailscale'
        fake.write_text('#!/bin/sh\nprintf "10%% ETA 00:01:00\\n"\nexec sleep 20\n')
        fake.chmod(0o700)
        cancel = threading.Event()
        children = []
        real_popen = subprocess.Popen

        def popen(*args, **kwargs):
            child = real_popen(*args, **kwargs)
            children.append(child)
            return child

        with patch.object(transfer.subprocess, 'Popen', side_effect=popen):
            with self.assertRaises(transfer.Cancelled):
                transfer.send_file(self.p/'original', '100.100.1.1', cancel,
                                   lambda *_: cancel.set(), str(fake))
        self.assertIsNotNone(children[0].returncode)

    def test_already_cancelled_skips_peer_discovery(self):
        cancel = threading.Event()
        cancel.set()
        item = self.p/'file.txt'
        item.write_text('fixture')
        with patch.object(transfer, 'discover') as discover_fn, patch.object(transfer, 'record'):
            self.assertEqual(transfer.run_transfer([item], '100.100.1.1', cancel, lambda *_: None)[0], 'cancel')
            discover_fn.assert_not_called()
        self.assertEqual(share_text.share('fixture', '100.100.1.1', cancel, lambda *_: None,
                                          discover_fn=discover_fn, record_fn=lambda *_a, **_kw: None)[0], 'cancel')
        discover_fn.assert_not_called()

    def test_offline_client_failure_does_not_confirm_send(self):
        fake = self.p/'fake-tailscale'
        fake.write_text('#!/bin/sh\nprintf "peer is offline\\n" >&2\nexit 73\n')
        fake.chmod(0o700)
        selected = self.p/'sample.txt'
        selected.write_text('fixture')
        with patch.dict(os.environ, {'XDG_CACHE_HOME': str(self.p)}), \
             patch.object(transfer, 'discover', return_value=[{'ip': '100.100.1.1', 'online': False}]), \
             patch.object(transfer, 'record') as write:
            result = transfer.run_transfer([selected], '100.100.1.1', threading.Event(),
                                           lambda *_: None, str(fake))
        self.assertEqual(result, ('error', 0, 'peer is offline'))
        write.assert_called_once()
        self.assertEqual(write.call_args.args[:3], ('send', 'error', 'sample.txt'))
        self.assertEqual(selected.read_text(), 'fixture')

    def test_text_privacy(self):
        data=[]; records=[]; text='é 🚀 https://example.org'
        state,_=share_text.share(text,'100.100.1.1',threading.Event(),lambda *a:None,discover_fn=lambda:[{'ip':'100.100.1.1'}],send_fn=lambda p,*a:data.append(p.read_bytes()),record_fn=lambda *a,**kw:records.append((a,kw)))
        self.assertEqual(state,'ok'); self.assertEqual(data,[text.encode()]); self.assertNotIn(text,str(records))
    def test_receive(self):
        p=self.p/'é (1).txt'; p.write_bytes(b'abc'); records=[]; notices=[]
        j=receive.Journal(self.p,lambda *a,**kw: records.append((a,kw)),lambda *a:notices.append(a))
        j.feed(f'waiting for file...wrote é.txt as {p} (3 bytes)'); j.feed('moved 1/1 files')
        self.assertEqual(records[0][1]['size'], 3)
        self.assertEqual(notices, [((p, 3), 1, self.p)])
    def test_receive_mixed_batch_uses_local_conflict_name_and_count(self):
        first = self.p/'sample.txt'
        conflict = self.p/'sample (1).txt'
        first.write_bytes(b'a')
        conflict.write_bytes(b'bb')
        records, notices = [], []
        journal = receive.Journal(self.p, lambda *args, **kw: records.append((args, kw)),
                                  lambda *args: notices.append(args))
        journal.feed(f'wrote sample.txt as {first} (1 bytes)')
        journal.feed(f'wrote sample.txt as {conflict} (2 bytes)')
        journal.feed(f'wrote sample.txt as {first} (5 bytes)')
        journal.feed('moved 3/4 files')
        journal.finish_batch()

        self.assertEqual([args[2] for args, _ in records[:2]], [first.name, conflict.name])
        self.assertEqual(records[1][1]['path'], str(conflict))
        self.assertNotIn('path', records[2][1])
        self.assertEqual(notices, [(None, 3, self.p)])

    def test_receiver_resets_batch_even_if_notification_fails(self):
        f = self.p/'sample.txt'
        f.write_bytes(b'a')
        def broken(*_):
            raise OSError('notification failed')

        journal = receive.Journal(self.p, lambda *_a, **_kw: None, broken)
        journal.feed(f'wrote sample.txt as {f} (1 bytes)')
        with self.assertRaises(OSError):
            journal.feed('moved 1/1 files')
        journal.finish_batch()

    def test_received_actions_exclude_links_and_special_files(self):
        from receive_actions import can_open, local_file

        original = self.p/'original.txt'
        original.write_text('fixture')
        link = self.p/'link.txt'
        link.symlink_to(original)
        fifo = self.p/'pipe.txt'
        os.mkfifo(fifo)
        self.assertTrue(can_open(original, self.p))
        self.assertIsNone(local_file(link, self.p))
        self.assertIsNone(local_file(fifo, self.p))
        original.chmod(0o700)
        self.assertFalse(can_open(original, self.p))

    def test_receive_fallback(self):
        records=[]; j=receive.Journal(self.p,lambda *a,**kw:records.append(a),lambda *a:None)
        j.feed('moved 2/2 files'); self.assertIn('2 fichier(s)',records[0][2])
    def test_favorite(self):
        f=self.p/'favorite'; dashboard.save_favorite('100.100.1.1',f)
        self.assertEqual(dashboard.preferred([{'ip':'100.100.1.2'},{'ip':'100.100.1.1'}],favorite=f,samsung=self.p/'none'),1)
    def test_panel_recent(self):
        p=self.p/'x.txt'; p.write_text('x'); db=self.p/'db'
        with patch.object(history,'DB',db): history.record('receive','ok',p.name,path=str(p),size=1)
        self.assertEqual(panel.recent(db,self.p)[0]['label'],'x.txt'); p.unlink(); self.assertEqual(panel.recent(db,self.p),[])

class Install(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.home=Path(self.tmp.name); self.obj=install.Installer(self.home,self.home/'data'); self.active=False; self.exists=False
        self.addCleanup(patch.stopall)
        patch.object(self.obj,'preflight').start(); patch.object(self.obj,'resolve',return_value='100.100.1.1').start()
        patch.object(install,'sysctl',side_effect=self.system).start()
    def system(self,*args,check=True):
        cmd=args[0]; rc=0; out=''
        if cmd=='cat': rc=0 if self.exists else 1
        elif cmd=='show': out=str(self.obj.base/'receive.py')
        elif cmd=='is-active': rc=0 if self.active else 3
        elif cmd=='stop': self.active=False
        elif cmd in ('start','enable'): self.active=True
        if check and rc: raise subprocess.CalledProcessError(rc,args)
        return SimpleNamespace(returncode=rc,stdout=out)
    def test_fresh_and_rollback(self):
        self.obj.install(panel=False); self.assertTrue(self.obj.unit.exists()); self.assertTrue(self.active)
        self.assertTrue((self.obj.base/'dashboard.py').is_file()); self.assertEqual(self.obj.target.read_text().strip(),'100.100.1.1')
        self.obj.restore(); self.assertFalse(self.obj.unit.exists()); self.assertFalse(self.obj.target.exists()); self.assertFalse(self.active)
    def test_upgrade_and_rollback(self):
        self.exists=self.active=True; self.obj.base.mkdir(parents=True); p=self.obj.base/'receive.py'; p.write_text('old'); self.obj.target.parent.mkdir(parents=True); self.obj.target.write_text('100.100.1.9\n')
        db=self.home/'.local/state/tailshare/history.sqlite3'; db.parent.mkdir(parents=True); db.write_bytes(b'history')
        self.obj.install(panel=False); self.assertNotEqual(p.read_text(),'old'); self.assertTrue(self.active)
        self.obj.restore(); self.assertEqual(p.read_text(),'old'); self.assertEqual(self.obj.target.read_text(),'100.100.1.9\n'); self.assertEqual(db.read_bytes(),b'history'); self.assertTrue(self.active)
    def test_failure_rollback(self):
        self.exists=self.active=True; self.obj.base.mkdir(parents=True); p=self.obj.base/'receive.py'; p.write_text('old')
        real=install.atomic
        def fail_once(path,data,mode=0o644):
            if path.name=='transfer.py': raise OSError('simulated failure')
            return real(path,data,mode)
        with patch.object(install,'atomic',side_effect=fail_once):
            with self.assertRaises(OSError): self.obj.install(panel=False)
        self.assertEqual(p.read_text(),'old'); self.assertTrue(self.active); self.assertFalse(self.obj.manifest.exists())
    def test_preserve_inactive(self):
        self.exists=True; self.obj.install(panel=False); self.assertFalse(self.active); self.obj.restore(); self.assertFalse(self.active)
    def test_refuse_second_install(self):
        self.obj.install(panel=False)
        with self.assertRaises(RuntimeError): self.obj.install(panel=False)
        self.obj.restore()
    def test_deferred_target(self):
        self.obj.install(panel=False,defer_target=True)
        self.assertEqual(self.obj.target.read_text().strip(),'')
        self.assertTrue(self.active)
        self.obj.restore(); self.assertFalse(self.obj.target.exists())
    def test_defer_preserves_existing(self):
        self.obj.target.parent.mkdir(parents=True); self.obj.target.write_text('100.100.1.1\n')
        with self.assertRaises(RuntimeError): self.obj.install(panel=False,defer_target=True)
        self.assertEqual(self.obj.target.read_text().strip(),'100.100.1.1')
    def test_source_setup_ignores_local_runtime_files(self):
        source = self.home/'source'
        for directory in ('src', 'panel', 'assets', 'packaging'):
            shutil.copytree(install.ROOT/directory, source/directory)
        local_script = source/'src/local_only.py'
        local_schema = source/'panel/schemas/local_only.gschema.xml'
        local_script.write_text('# fixture')
        local_schema.write_text('<schemalist/>')

        def compile_schema(*args, **kwargs):
            schemas = Path(args[-1])
            self.assertFalse((schemas/local_schema.name).exists())
            (schemas/'gschemas.compiled').write_bytes(b'fixture')
            return SimpleNamespace(returncode=0, stdout='')

        with patch.object(install, 'ROOT', source), patch.object(install, 'run', side_effect=compile_schema):
            self.obj.install(panel=True)
        self.assertFalse((self.obj.base/local_script.name).exists())
        self.assertFalse((self.obj.ext/'schemas'/local_schema.name).exists())
        self.assertTrue((self.obj.base/'receive.py').is_file())

    def test_panel_plan(self):
        def fake(*args,**kw):
            if args[0]=='glib-compile-schemas': (Path(args[-1])/'gschemas.compiled').write_bytes(b'fake')
            return SimpleNamespace(returncode=0,stdout='')
        with patch.object(install,'run',side_effect=fake):
            self.obj.install(panel=True)
            self.assertTrue((self.obj.ext/'metadata.json').is_file()); self.assertTrue((self.obj.ext/'schemas/gschemas.compiled').is_file())
            self.obj.restore(); self.assertFalse(self.obj.ext.exists())

if __name__=='__main__': unittest.main()
