# SendSpan — coding-agent instructions

## Baseline and purpose
SendSpan started as TailShare v1.9.6, tested on Ubuntu 26.04, GNOME 50, GTK4 and Libadwaita. It provides file, folder (ZIP), and explicit text sharing via Tailscale Taildrop, a native Nautilus extension, a GNOME Shell panel extension, automatic reception, notifications, and local SQLite history. No additional network service or account is required. The user approved replacing the former pictogram with a distinct original mark on the blue/green gradient tile. Keep that design and optional thumbnails (outgoing previews off by default). Read README.md, SECURITY-REVIEW.md and ROADMAP.md before changes.

## Working rules
- Work in the repository, not in the live installed application. Do not run sudo, install packages, change systemd units, VPN settings, GNOME settings/extensions, or overwrite the user's home-directory configuration without explicit approval. Use disposable temporary directories and mocks for tests. Never access or commit real received files, history, target addresses, credentials or other personal data.
- Preserve file integrity, the existing Taildrop transport and recipient checks, opt-in text sharing, and user settings. Keep the receiver and Nautilus/GNOME integrations functional. Avoid adding background processes, polling, dependencies or network traffic without justification.
- Keep native GTK4/Libadwaita, French/English UI, accessibility and system themes. Do not redesign the validated logo or UI unless requested. Avoid scope creep; measure performance before claiming improvements.
- Prefer small, reviewable commits and tests for each fix. No destructive git operations; no automatic push, public repository switch, release publication, or license selection without owner approval. Do not add a license claiming rights over third-party artwork. The former artwork remains in the private Git history. Keep that history private and use a clean source snapshot for public release.
- Report what was tested versus simulated, what remains unverified, and any changes requiring a live session. Do not claim real GTK or network validation from mocked tests.

## Build and tests
Run from the root:
- `python3 -m unittest discover -s tests -v` (57 tests at handoff)
- `python3 -m compileall -q src install.py tests`
- `bash -n packaging/build-deb.sh install.sh`
- `bash packaging/build-deb.sh /tmp/sendspan-dev.deb`
- `dpkg-deb --info /tmp/sendspan-dev.deb` and `dpkg-deb --contents /tmp/sendspan-dev.deb`
- For a real GUI smoke test on the user's Ubuntu with dependencies already installed, request approval before running `/usr/bin/python3 src/ui.py` (it reads the current user configuration). Do not initiate actual file transfers or modify history/preferences without approval.

## Important architecture
- `src/ui.py`, `src/ui_logic.py`: main Libadwaita application and helpers.
- `src/transfer.py`, `src/devices.py`: send engine, archive preparation and peer checks.
- `src/receive.py`, `src/receive_actions.py`, `src/history.py`: receiver, notifications, SQLite.
- `src/airdrop_maison.py`, `src/panel.py`, `panel/`: desktop integrations.
- `install.py`, `packaging/`: per-user setup, update-ui, rollback, uninstall and system DEB. APT alone does not update old per-user copies. Preserve the existing migration backup; design a safe full upgrade path before 2.0.
- `assets/sendspan.svg`: original bundled logo. The earlier Flaticon-derived artwork is confined to private history.
