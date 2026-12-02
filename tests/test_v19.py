import os, sys, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT)]
import history, transfer, devices, sendspan_i18n as i18n, install
from test_sendspan import Install

class NewSecurity(unittest.TestCase):
    def test_history_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); real=p/'real'; real.write_text('safe'); link=p/'db'; link.symlink_to(real)
            with patch.object(history,'DB',link), self.assertRaises(OSError): history.connect()
            self.assertEqual(real.read_text(),'safe')
    def test_nonpersonal_recipient(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data'; p.write_bytes(b'original')
            with patch.object(transfer,'discover',return_value=[]), patch.object(transfer,'send_file') as send, patch.object(transfer,'record'):
                self.assertEqual(transfer.run_transfer([p],'100.100.1.1',threading.Event(),lambda *_:None)[0],'error'); send.assert_not_called()
    def test_peer_ip_range(self):
        status={'Self':{'UserID':1},'Peer':{'a':{'UserID':1,'TailscaleIPs':['192.168.1.2']},'b':{'UserID':1,'TailscaleIPs':['100.100.1.2']}}}
        self.assertEqual([x['ip'] for x in devices.parse_devices(status)],['100.100.1.2'])
    def test_archive_symlink_parent(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); real=p/'real'; real.mkdir(); (real/'f').write_text('safe'); alias=p/'alias'; alias.symlink_to(real,target_is_directory=True)
            with self.assertRaises(ValueError):transfer.kind(alias/'f')
    def test_locale(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'XDG_CONFIG_HOME':d,'SENDSPAN_LANG':'en'}):
            i18n.language.cache_clear()
            try:
                self.assertEqual(i18n.tr('Envoyer'),'Send'); self.assertEqual(i18n.tr('untranslated'),'untranslated')
                i18n.set_language('fr'); self.assertEqual(i18n.language_setting(),'fr')
                from ui_logic import sizefmt
                self.assertEqual(sizefmt(1024),'1.0 KiB')
                self.assertEqual(i18n.setting_path().stat().st_mode&0o777,0o600)
            finally:i18n.language.cache_clear()
    def test_preference_and_locale_fallback(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'XDG_CONFIG_HOME':d,'SENDSPAN_LANG':'','TAILSHARE_LANG':'','LANGUAGE':'en_US:en'}):
            i18n.language.cache_clear()
            try:
                self.assertEqual(i18n.language(),'en'); i18n.set_language('fr'); i18n.language.cache_clear(); self.assertEqual(i18n.language(),'fr')
            finally:i18n.language.cache_clear()

# Reuse the installer fixture without inheriting its test methods.
class Uninstall(unittest.TestCase):
    setUp=Install.setUp
    system=Install.system
    def test_uninstall_fresh_preserves_user_data(self):
        self.obj.install(panel=False); self.exists=True
        db=self.home/'.local/state/tailshare/history.sqlite3'; db.write_bytes(b'preserve')
        self.obj.uninstall(); self.assertFalse(self.obj.unit.exists()); self.assertFalse((self.obj.base/'ui.py').exists()); self.assertEqual(db.read_bytes(),b'preserve'); self.assertTrue(self.obj.target.exists())
    def test_uninstall_refuses_changed_file(self):
        self.obj.install(panel=False); self.exists=True
        p=self.obj.base/'ui.py'; p.write_text('custom')
        with self.assertRaises(RuntimeError): self.obj.uninstall()
        self.assertEqual(p.read_text(),'custom'); self.assertTrue(self.active)
    def test_uninstall_legacy_receiver(self):
        self.exists=self.active=True
        self.obj.unit.parent.mkdir(parents=True); self.obj.unit.write_text('original unit')
        self.obj.dropin.parent.mkdir(); self.obj.dropin.write_text('[Service]\nExecStart=\nExecStart=/usr/bin/python3 "%h/.local/libexec/airdrop-maison/receive.py"\n')
        self.obj.install(panel=False); self.obj.uninstall()
        self.assertEqual(self.obj.unit.read_text(),'original unit'); self.assertFalse(self.obj.dropin.exists()); self.assertFalse(self.active)
# Do not expose imported unittest class twice to discovery.
del Install
