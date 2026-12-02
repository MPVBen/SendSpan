# Contributing to SendSpan

Keep changes focused and preserve the native GTK appearance, the Taildrop transport and existing preferences. Add a regression test when you fix a reproducible problem. In reports and examples, use fictional device names, files and addresses. Keep personal installs, GNOME preferences and Tailscale settings out of automated tests.

## Local checks

From the repository root, with Python, Pillow and AppStream tools available, run the unit tests and the build checks.

```sh
SENDSPAN_LANG=fr python3 -m unittest discover -s tests -v
python3 -m compileall -q src install.py tests
bash -n install.sh
bash -n packaging/build-deb.sh
sh -n packaging/sendspan
glib-compile-schemas --strict --dry-run panel/schemas
desktop-file-validate packaging/io.github.mpvben.sendspan.desktop
bash packaging/build-deb.sh /tmp/sendspan-dev.deb
bash packaging/check-deb.sh /tmp/sendspan-dev.deb
```

For the isolated GTK integration test, use the system Python with GTK, Libadwaita and `gtk4-broadwayd` installed. It creates a disposable home directory and uses simulated system and Tailscale commands.

```sh
G_DEBUG=fatal-warnings /usr/bin/python3 tests/gtk_benchmark.py --check --lang fr
G_DEBUG=fatal-warnings /usr/bin/python3 tests/gtk_benchmark.py --check --lang en
```

The source installer and the DEB share the lists of runtime files in `src/sendspan_meta.py`. Update the lists when adding or removing a Python module or GNOME panel asset.

## Manual GNOME 50 check

Use an authorized test session on Ubuntu 26.04 and record the versions of GNOME, Nautilus and Tailscale. Verify a fresh setup and an upgrade from TailShare 1.9.6 or a development build. Check sender and recipient selection, file and folder sends, reception including duplicate filenames, cancellation, history, optional previews, the panel and grouping under the current dock icon. Check keyboard navigation, compact windows, light and dark themes and both interface languages. Use synthetic files and a test device you control.

For screenshots, use a test account and synthetic transfer history. Keep device names, addresses, personal paths and unrelated notifications out of the frame.

Describe what you verified and identify checks that still require a live session. [Audit and benchmark method](AUDIT-2.0.md)
