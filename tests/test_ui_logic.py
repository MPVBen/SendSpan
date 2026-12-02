import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from ui_logic import sizefmt, file_icon, filter_rows, summary, datefmt
class Presentation(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(direction='send',status='ok',label='Été.jpg',target='phone',ts='2026-12-02T15:00:00+01:00',size=1024),dict(direction='receive',status='ok',label='Document.pdf',target=None,ts='2026-12-02T15:01:00+01:00',size=None),dict(direction='send',status='error',label='Test.zip',target='phone',ts='2026-12-02T15:02:00+01:00',size=4096)]
    def test_filter(self):
        self.assertEqual(filter_rows(self.rows,'send','ÉTÉ','ok'),self.rows[:1]); self.assertEqual(filter_rows(self.rows,'receive'),self.rows[1:2]); self.assertEqual(filter_rows(self.rows,status='error'),self.rows[2:]); self.assertEqual(filter_rows(self.rows,query='absent'),[])
    def test_summary(self): self.assertEqual(summary(self.rows),(1,1,1024))
    def test_sizefmt(self): self.assertEqual(sizefmt(None),'—'); self.assertEqual(sizefmt(1024),'1,0 Kio'); self.assertEqual(sizefmt(0),'0 o')
    def test_file_icon(self):
        self.assertEqual(file_icon('photo.JPG'),'image-x-generic-symbolic'); self.assertEqual(file_icon('Archive.zip'),'package-x-generic-symbolic')
        with tempfile.TemporaryDirectory() as d:self.assertEqual(file_icon(d),'folder-symbolic')
        self.assertEqual(datefmt('bad'),'bad')

class PreviewAndProgress(unittest.TestCase):
    def test_mailbox_coalesces(self):
        from ui_logic import ProgressMailbox
        b=ProgressMailbox(); self.assertIsNone(b.take())
        for i in range(1000):b.put('file','detail',i/1000,i/1000)
        self.assertEqual(b.take(),('file','detail',.999,.999)); self.assertIsNone(b.take())
    def test_preview_formats_and_limits(self):
        from ui_logic import thumbnail_key, MAX_PREVIEW_BYTES
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); p=d/'Été.jpg'; p.write_bytes(b'fake'); self.assertIsNotNone(thumbnail_key(p,d)); self.assertIsNone(thumbnail_key(p,d/'other'))
            link=d/'link.png'; link.symlink_to(p); self.assertIsNone(thumbnail_key(link,d)); p.chmod(0o700); self.assertIsNone(thumbnail_key(p,d)); p.chmod(0o600)
            with p.open('wb') as f:f.truncate(MAX_PREVIEW_BYTES+1)
            self.assertIsNone(thumbnail_key(p,d)); q=d/'x.svg'; q.write_bytes(b'<svg/>'); self.assertIsNone(thumbnail_key(q,d))
    def test_real_thumbnail_and_replaced_file(self):
        import io
        try:from PIL import Image
        except ImportError:self.skipTest('Pillow optional')
        from ui_logic import thumbnail_key, thumbnail_png
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); p=d/'photo.jpg'; Image.new('RGB',(800,400),'red').save(p); before=p.read_bytes(); key=thumbnail_key(p,d)
            with Image.open(io.BytesIO(thumbnail_png(key,d))) as out:self.assertEqual(out.size,(128,64)); self.assertEqual(out.format,'PNG')
            self.assertEqual(p.read_bytes(),before); p.write_bytes(b'not an image'); self.assertIsNone(thumbnail_png(key,d)); self.assertIsNone(thumbnail_png(thumbnail_key(p,d),d))
    def test_large_thumbnail_keeps_output_when_serialized(self):
        from unittest.mock import MagicMock, patch
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow optional')
        from ui_logic import thumbnail_key, thumbnail_png
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)/'preview.png'
            Image.new('RGB', (250, 150), 'blue').save(p)
            key = thumbnail_key(p)
            original = thumbnail_png(key)
            slot = MagicMock()
            with patch('ui_logic.LARGE_PREVIEW_PIXELS', 100), patch('ui_logic.LARGE_PREVIEW_SLOT', slot):
                self.assertEqual(thumbnail_png(key), original)
            slot.__enter__.assert_called_once_with()
            slot.__exit__.assert_called_once_with(None, None, None)

    def test_large_dimensions_rejected(self):
        from unittest.mock import patch
        try:from PIL import Image
        except ImportError:self.skipTest('Pillow optional')
        from ui_logic import thumbnail_key, thumbnail_png
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); p=d/'photo.png'; Image.new('RGB',(20,20)).save(p)
            with patch('ui_logic.MAX_PREVIEW_PIXELS',100):self.assertIsNone(thumbnail_png(thumbnail_key(p,d),d))


class PreviewPreferences(unittest.TestCase):
    def test_default_and_persistence(self):
        from ui_logic import load_previews, save_previews
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config'/'previews'; self.assertTrue(load_previews(p))
            save_previews(p,False); self.assertFalse(load_previews(p)); self.assertEqual(p.stat().st_mode & 0o777,0o600)
            save_previews(p,True); self.assertTrue(load_previews(p))
    def test_invalid_preference(self):
        from ui_logic import load_previews
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'previews'; p.write_bytes(b'\xff'); self.assertTrue(load_previews(p))
    def test_failed_write_preserves_setting(self):
        from ui_logic import load_previews, save_previews
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'previews'; save_previews(p,False)
            with patch('os.replace',side_effect=OSError('simulated')):
                with self.assertRaises(OSError):save_previews(p,True)
            self.assertFalse(load_previews(p)); self.assertEqual(list(Path(d).iterdir()),[p])

class DevicesAndOptionalPreviews(unittest.TestCase):
    def test_device_totals(self):
        from ui_logic import peer_totals
        rows=[dict(direction='send',status='ok',target='100.1.1.1',size=123),dict(direction='send',status='ok',target='100.1.1.1',size=None),dict(direction='receive',status='ok',target='100.1.1.1',size=900),dict(direction='send',status='cancel',target='100.1.1.1',size=999),dict(direction='send',status='ok',target='100.1.1.2',size=456)]
        self.assertEqual(peer_totals(rows,'100.1.1.1'),(2,123)); self.assertEqual(peer_totals(rows,'100.1.1.2'),(1,456)); self.assertEqual(peer_totals(rows,'other'),(0,0))
    def test_preview_privacy_truth_table(self):
        from ui_logic import preview_allowed
        for outgoing in (False,True):
            for incoming in (False,True):
                self.assertFalse(preview_allowed(False,outgoing,incoming)); self.assertEqual(preview_allowed(True,outgoing,incoming),incoming or outgoing)
    def test_optional_defaults(self):
        from ui_logic import load_previews, save_previews
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'optional'; self.assertFalse(load_previews(p,False)); p.write_text('broken'); self.assertFalse(load_previews(p,False)); save_previews(p,True); self.assertTrue(load_previews(p,False)); save_previews(p,False); self.assertFalse(load_previews(p,False))
    def test_outgoing_thumbnail_security(self):
        import io
        from PIL import Image
        from ui_logic import thumbnail_key, thumbnail_png
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); p=d/'a.png'; Image.new('RGB',(200,100),'blue').save(p); before=p.read_bytes(); key=thumbnail_key(p)
            self.assertIsNotNone(key); self.assertEqual(Image.open(io.BytesIO(thumbnail_png(key))).size,(128,64)); self.assertEqual(p.read_bytes(),before)
            link=d/'link.png'; link.symlink_to(p); self.assertIsNone(thumbnail_key(link)); self.assertIsNone(thumbnail_key(Path('a.png')))
            other=d/'alias'; other.symlink_to(d,target_is_directory=True); self.assertIsNone(thumbnail_key(other/'a.png'))
            p.write_bytes(b'changed'); self.assertIsNone(thumbnail_png(key)); p.unlink(); self.assertIsNone(thumbnail_key(p))
    def test_device_icon(self):
        from ui_logic import device_icon
        self.assertEqual(device_icon('Android'),'phone-symbolic'); self.assertEqual(device_icon('Linux'),'computer-symbolic'); self.assertEqual(device_icon(None),'network-workgroup-symbolic')

class SetupPreferences(unittest.TestCase):
    def test_android_choices(self):
        from ui_logic import android_choices
        peers=[dict(ip='100.100.1.1',os='Android'),dict(ip='100.100.1.2',os='linux'),dict(ip='192.168.1.1',os='android'),dict(ip='bad',os='android')]
        self.assertEqual(android_choices(peers),peers[:1])
    def test_configure_explicit_target(self):
        from ui_logic import configure_target,read_target
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'config'/'target'; self.assertEqual(read_target(p),'')
            peers=[dict(ip='100.100.1.1',os='android')]; configure_target('100.100.1.1',peers,p)
            self.assertEqual(read_target(p),'100.100.1.1'); self.assertEqual(p.stat().st_mode & 0o777,0o600)
            with self.assertRaises(ValueError):configure_target('100.100.1.2',peers,p)
            self.assertEqual(read_target(p),'100.100.1.1')
    def test_target_symlink(self):
        from ui_logic import configure_target
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'target'; real=Path(d)/'real'; real.write_text('unchanged'); p.symlink_to(real)
            with self.assertRaises(ValueError):configure_target('100.100.1.1',[dict(ip='100.100.1.1',os='android')],p)
            self.assertEqual(real.read_text(),'unchanged')
    def test_shortcut_uniqueness(self):
        from ui_logic import SHORTCUTS
        self.assertEqual(len({s[0] for s in SHORTCUTS}),len(SHORTCUTS)); self.assertEqual(len({s[2] for s in SHORTCUTS}),len(SHORTCUTS))
