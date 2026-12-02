"""Measure SendSpan with real GTK widgets and a disposable Broadway session."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch


def run_session(repo, page, check, language):
    with tempfile.TemporaryDirectory(prefix='tailshare-gtk-') as name:
        home = Path(name)
        (home/'fixture').touch()
        env = dict(os.environ, HOME=name, XDG_RUNTIME_DIR=name,
                   XDG_DATA_HOME=str(home/'data'), XDG_CONFIG_HOME=str(home/'config'),
                   XDG_CACHE_HOME=str(home/'cache'), GDK_BACKEND='broadway',
                   BROADWAY_DISPLAY=':17', GTK_A11Y='test' if check else 'none',
                   GSETTINGS_BACKEND='memory',
                   DBUS_SESSION_BUS_ADDRESS=f'unix:path={home}/no-bus',
                   SENDSPAN_LANG=language, TAILSHARE_LANG=language, PYTHONDONTWRITEBYTECODE='1')
        with (home/'broadway.log').open('w+') as log:
            server = subprocess.Popen(['gtk4-broadwayd', env['BROADWAY_DISPLAY']],
                                      env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    log.seek(0)
                    if 'Listening' in log.read():
                        break
                    if server.poll() is not None:
                        log.seek(0)
                        raise RuntimeError(log.read())
                    time.sleep(.02)
                else:
                    raise RuntimeError('Broadway startup timed out')
                args = [sys.executable, __file__, '--repo', str(repo), '--page', page,
                        '--fixture-home', name]
                if check:
                    args.append('--check')
                subprocess.run(args, env=env, check=True, timeout=30)
            finally:
                server.terminate()
                server.wait(timeout=5)


def measure(repo, page, check, home):
    if Path.home() != home or not (home/'fixture').is_file():
        raise RuntimeError('Use the disposable session launched by this script')
    sys.path.insert(0, str(repo/'src'))
    start = time.perf_counter()
    import history
    import ui
    from gi.repository import Adw, Gio, GLib, Gtk
    import_start = time.perf_counter() - start

    drop = home/'Downloads/Taildrop'
    drop.mkdir(parents=True)
    target = home/'.config/airdrop-maison/target'
    target.parent.mkdir(parents=True)
    target.write_text('100.100.1.1\n')
    for index in range(200):
        path = drop/f'synthetic-{index}.txt'
        path.write_text('fixture')
        history.record('receive' if index % 2 else 'send', 'ok', path.name, path=str(path), size=7)

    calls = Counter()

    def stub(args, **kwargs):
        name = Path(args[0]).name
        calls[name] += 1
        output = {
            'xdg-user-dir': str(drop.parent)+'\n',
            'tailscale': json.dumps({'BackendState': 'Running', 'Self': {'UserID': 1}}),
            'systemctl': 'active\n',
        }[name]
        return subprocess.CompletedProcess(args, 0, output if kwargs.get('text') else output.encode(), '')

    ctx = GLib.MainContext.default()

    def drain(win):
        end = time.monotonic() + 8
        while win.history_loading or win.loading or ctx.pending():
            if time.monotonic() > end:
                raise TimeoutError('GTK')
            if ctx.pending():
                ctx.iteration(False)
            else:
                time.sleep(.001)

    with patch.object(subprocess, 'run', stub):
        app = Adw.Application(application_id=getattr(ui, 'APP_ID', 'io.github.tailshare.Desktop'),
                              flags=Gio.ApplicationFlags.NON_UNIQUE)
        app.register()
        start = time.perf_counter()
        win = ui.Window(app, page)
        win.present()
        drain(win)
        print(f'ready_ms={(import_start + time.perf_counter()-start)*1000:.1f} '
              f'startup_calls={dict(calls)} page={page}')
        print(next(line for line in Path('/proc/self/status').read_text().splitlines()
                   if line.startswith('VmRSS:')))
        calls.clear()
        if page == 'history':
            first_widget = win.history_list.get_first_child()
            start = time.perf_counter()
            for _ in range(25):
                win.refresh_history(force=True)
                drain(win)
            print(f'25_refresh_ms={(time.perf_counter()-start)*1000:.1f} calls={dict(calls)}')
        if check:
            assert len(win.rows) == 200 and win.is_active()
            for widget in (win.refresh_button, win.menu_toggle, win.text_picker,
                           win.editor, win.search, win.direction, win.outcome, win.theme,
                           win.setup_picker):
                assert Gtk.test_accessible_has_property(widget, Gtk.AccessibleProperty.LABEL), widget
            assert win.refresh_button.grab_focus()
            assert win.get_focus() == win.refresh_button
            assert app.get_accels_for_action('win.send')
            assert win.activate_action('win.send', None)
            assert win.stack.get_visible_child_name() == 'send'
            win.navigate('history')
            drain(win)
            assert win.history_list.get_first_child() == first_widget
            assert win.receive_list.get_first_child() is None
            win.navigate('receive')
            drain(win)
            assert win.receive_list.get_first_child() is not None
            win.navigate('history')
            drain(win)
            assert win.history_list.get_first_child() == first_widget
            (drop/win.rows[0]['label']).unlink()
            win.refresh_history(force=True)
            drain(win)
            assert win.history_list.get_first_child() != first_widget
            win.refresh_history()
            history.clear()
            win.refresh_history(force=True)
            drain(win)
            assert win.rows == []
        win.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--page', choices=('home', 'history'), default='history')
    parser.add_argument('--check', action='store_true', help='also check refresh and accessibility')
    parser.add_argument('--lang', choices=('fr', 'en'), default='fr')
    parser.add_argument('--fixture-home', type=Path, help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.check and options.page != 'history':
        parser.error('--check uses the history page')
    if options.fixture_home:
        measure(options.repo, options.page, options.check, options.fixture_home)
    else:
        run_session(options.repo.resolve(), options.page, options.check, options.lang)
