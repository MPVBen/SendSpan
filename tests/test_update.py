import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import install
from test_sendspan import Install


class Update(unittest.TestCase):
    setUp = Install.setUp
    system = Install.system

    def fake_run(self, *args, **kwargs):
        if args[0] == 'glib-compile-schemas':
            (Path(args[-1])/'gschemas.compiled').write_bytes(b'compiled schema')
        return SimpleNamespace(returncode=0, stdout='')

    def legacy(self, panel=False):
        self.obj.install(panel=panel)
        self.exists = True
        self.launcher = self.obj.data/'applications'/f'{install.APP_ID}.desktop'
        self.alias = self.obj.data/'applications/tailshare.desktop'
        self.logo = self.obj.data/f'icons/hicolor/scalable/apps/{install.APP_ID}.svg'
        self.receiver = self.obj.base/'receive.py'
        self.extension = self.obj.data/'nautilus-python/extensions/airdrop_maison.py'
        manifest = json.loads(self.obj.manifest.read_text())
        self.old_launcher = self.obj.data/'applications'/f'{install.LEGACY_APP_ID}.desktop'
        self.old_logo = self.obj.data/f'icons/hicolor/scalable/apps/{install.LEGACY_APP_ID}.svg'
        renamed = {
            self.launcher: self.old_launcher,
            self.logo: self.old_logo,
            self.obj.data/'applications/sendspan-text.desktop': self.obj.data/'applications/tailshare-text.desktop',
            self.obj.base/'sendspan_meta.py': self.obj.base/'tailshare_meta.py',
            self.obj.base/'sendspan_i18n.py': self.obj.base/'tailshare_i18n.py',
        }
        for row in manifest['files']:
            path = Path(row['path'])
            if path in renamed:
                path.rename(renamed[path])
                row['path'] = str(renamed[path])
        manifest['files'].append(dict(path=str(self.alias), existed=False, slot='unused', mode=None))
        self.old = {
            self.alias: b'[Desktop Entry]\nExec=/usr/bin/tailshare\nNoDisplay=true\n',
            self.old_logo: b'old icon',
            self.receiver: b'old receiver',
            self.extension: b'old Nautilus integration',
            self.obj.base/'ui.py': b'old ui',
        }
        if panel:
            self.old[self.obj.ext/'extension.js'] = b'old panel'
        for path, content in self.old.items():
            path.write_bytes(content)
            row = next(r for r in manifest['files'] if r['path'] == str(path))
            row['installed_sha256'] = install.digest(content)
        self.obj.manifest.write_text(json.dumps(manifest))

    def test_full_upgrade_idempotent_uninstall(self):
        with patch.object(install, 'run', side_effect=self.fake_run):
            self.legacy(panel=True)
            self.obj.target.write_text('100.100.1.9\n')
            before_slots = {p.name: p.read_bytes() for p in self.obj.backup.iterdir()
                            if p != self.obj.manifest}
            with patch.object(install, 'sysctl', wraps=self.system) as ctl:
                self.obj.update()
                ctl.assert_any_call('stop', install.SERVICE)
                ctl.assert_any_call('start', install.SERVICE)
                ctl.reset_mock()
                self.obj.update()
                ctl.assert_not_called()
        self.assertEqual(self.receiver.read_bytes(), (install.ROOT/'src/receive.py').read_bytes())
        self.assertEqual(self.extension.read_bytes(), (install.ROOT/'src/airdrop_maison.py').read_bytes())
        self.assertEqual((self.obj.ext/'extension.js').read_bytes(), (install.ROOT/'panel/extension.js').read_bytes())
        metadata = json.loads((self.obj.ext/'metadata.json').read_text())
        self.assertEqual(metadata['version-name'], install.VERSION)
        self.assertEqual(self.logo.read_bytes(), install.brand_asset())
        self.assertIn(b'StartupWMClass='+install.APP_ID.encode(), self.launcher.read_bytes())
        self.assertIn(str(self.obj.base/'ui.py').encode(), self.launcher.read_bytes())
        self.assertFalse(self.alias.exists())
        self.assertFalse(self.old_launcher.exists())
        self.assertFalse(self.old_logo.exists())
        self.assertFalse((self.obj.base/'tailshare_meta.py').exists())
        self.assertEqual(before_slots, {p.name: p.read_bytes() for p in self.obj.backup.iterdir()
                                       if p != self.obj.manifest})
        self.assertEqual(self.obj.target.read_text(), '100.100.1.9\n')
        self.assertTrue(self.active)
        self.obj.uninstall()
        for path in (self.launcher, self.alias, self.logo, self.extension, self.receiver):
            self.assertFalse(path.exists())

    def test_inactive_receiver_and_no_panel(self):
        self.legacy()
        self.active = False
        with patch.object(install, 'sysctl', wraps=self.system) as ctl:
            self.obj.update()
        self.assertFalse(self.obj.ext.exists())
        self.assertFalse(self.active)
        self.assertNotIn('start', [call.args[0] for call in ctl.call_args_list])
        self.assertNotIn('stop', [call.args[0] for call in ctl.call_args_list])

    def test_refuse_modified_or_missing_copy(self):
        self.legacy()
        self.extension.write_text('custom')
        with self.assertRaises(RuntimeError):
            self.obj.update()
        self.extension.unlink()
        with self.assertRaises(RuntimeError):
            self.obj.update()
        self.assertEqual(self.receiver.read_bytes(), self.old[self.receiver])
        self.assertFalse(self.launcher.exists())
        self.assertTrue(self.active)

    def test_refuse_unmanaged_desktop_shadow(self):
        self.legacy()
        self.launcher.write_text('personal launcher')
        with self.assertRaises(RuntimeError):
            self.obj.update()
        self.assertEqual(self.launcher.read_text(), 'personal launcher')
        self.assertFalse(self.obj.pending.exists())

    def test_rollback_refuses_local_edits_after_upgrade(self):
        self.legacy()
        self.obj.update()
        self.launcher.write_text('personal launcher')
        with self.assertRaises(RuntimeError):
            self.obj.restore()
        self.assertEqual(self.launcher.read_text(), 'personal launcher')
        self.assertTrue(self.obj.manifest.is_file())
        self.assertTrue(self.active)

    def test_io_failure_restores_old_files_and_service(self):
        self.legacy()
        original = self.obj.manifest.read_bytes()
        real = install.atomic

        def fail(path, content, mode=0o644):
            if path == self.receiver:
                raise OSError('simulated write failure')
            return real(path, content, mode)

        with patch.object(install, 'atomic', side_effect=fail), self.assertRaises(OSError):
            self.obj.update()
        self.assertEqual(self.obj.manifest.read_bytes(), original)
        for path, content in self.old.items():
            self.assertEqual(path.read_bytes(), content)
        self.assertFalse(self.launcher.exists())
        self.assertFalse(self.obj.pending.exists())
        self.assertTrue(self.active)

    def test_retry_after_interruption(self):
        self.legacy()
        real = install.atomic

        def fail(path, content, mode=0o644):
            if path == self.extension:
                raise OSError('simulated interruption')
            return real(path, content, mode)

        # Simulate the subset of files written just before a kill, with no exception handler.
        with patch.object(install, 'atomic', side_effect=fail), \
             patch.object(self.obj, 'recover_update'), self.assertRaises(OSError):
            self.obj.update()
        self.assertTrue(self.obj.pending.is_dir())
        self.assertFalse(self.alias.exists())
        self.assertFalse(self.active)
        self.obj.update()
        self.assertFalse(self.obj.pending.exists())
        self.assertTrue(self.active)
        self.assertEqual(self.receiver.read_bytes(), (install.ROOT/'src/receive.py').read_bytes())

    def test_original_rollback_and_managed_retired_copy(self):
        self.legacy()
        retired = self.obj.base/'retired.py'
        retired.write_bytes(b'old component')
        manifest = json.loads(self.obj.manifest.read_text())
        manifest['files'].append(dict(path=str(retired), existed=False, slot='unused', mode=None,
                                      installed_sha256=install.digest(retired.read_bytes())))
        self.obj.manifest.write_text(json.dumps(manifest))
        self.obj.update()
        self.assertFalse(retired.exists())
        self.obj.update()
        self.obj.restore()
        self.assertFalse(self.receiver.exists())
        self.assertFalse(self.launcher.exists())


del Install
