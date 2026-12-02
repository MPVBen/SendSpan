import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import history
import panel
from ui_logic import history_path_signature


class Refresh(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.db = self.root/'history'/'tailshare.sqlite3'
        self.addCleanup(patch.stopall)
        patch.object(history, 'DB', self.db).start()

    def test_read_missing_and_uninitialized_journal_does_not_create_schema(self):
        self.assertEqual(history.entries(), [])
        self.assertFalse(self.db.parent.exists())
        self.db.parent.mkdir()
        self.db.touch()
        self.assertEqual(history.entries(), [])
        self.assertEqual(self.db.stat().st_size, 0)
        history.record('receive', 'ok', 'fixture')
        self.assertEqual([row['label'] for row in history.entries()], ['fixture'])

    def test_panel_and_ui_reject_symlinked_journal(self):
        history.record('receive', 'ok', 'fixture')
        actual = self.db.with_name('original.sqlite3')
        self.db.rename(actual)
        self.db.symlink_to(actual)
        with self.assertRaises(OSError):
            history.entries()
        self.assertEqual(panel.recent(self.db, self.root), [])

    def test_reader_can_query_during_uncommitted_write(self):
        history.record('receive', 'ok', 'first')
        conn = sqlite3.connect(self.db)
        self.addCleanup(conn.close)
        conn.execute("UPDATE transfers SET label='changed'")
        self.assertEqual(history.entries()[0]['label'], 'first')
        conn.commit()
        self.assertEqual(history.entries()[0]['label'], 'changed')

    def test_file_changes_invalidate_unchanged_rows(self):
        path = self.root/'received.txt'
        path.write_text('fixture')
        rows = [{'path': str(path)}, {'path': str(path)}, {'path': None}]
        old = history_path_signature(rows)
        self.assertEqual(len(old), 1)
        self.assertEqual(history_path_signature(rows), old)
        path.chmod(0o700)
        self.assertNotEqual(history_path_signature(rows), old)
        path.unlink()
        self.assertEqual(history_path_signature(rows), ((str(path), None),))

    def test_status_uses_one_cli_result_for_panel_and_peers(self):
        calls = []
        target = self.root/'target'
        target.write_text('100.100.1.1')
        state = {'BackendState': 'Running', 'Self': {'UserID': 1},
                 'Peer': {'phone': {'UserID': 1, 'HostName': 'fixture',
                                    'TailscaleIPs': ['100.100.1.1'], 'Online': True}}}

        def run(args, timeout=5):
            calls.append(Path(args[0]).name)
            return (0, json.dumps(state) if args[0].endswith('tailscale') else 'active')

        with patch.object(panel, 'TARGET', target):
            summary, devices, error = panel.inspect_status(False, run)
        self.assertEqual(calls, ['tailscale', 'systemctl'])
        self.assertEqual(summary['phone'], 'online')
        self.assertEqual(devices[0]['name'], summary['name'])
        self.assertEqual(error, '')

    def test_unavailable_status_still_reports_receiver(self):
        def run(args, timeout=5):
            return (1, '') if args[0].endswith('tailscale') else (0, 'active')

        state, devices, error = panel.inspect_status(False, run)
        self.assertEqual(state['backend'], 'unknown')
        self.assertEqual(state['receiver'], 'active')
        self.assertEqual(devices, [])
        self.assertTrue(error)
