# Changelog

## 2.0.0-rc.1

- Adopted SendSpan as the public name and `sendspan` as the command and Debian package.
- Licensed the source code and text documentation under MIT and the original SVG icon under CC BY 4.0.
- Added AppStream metadata and tested migration of the old managed TailShare launchers and icon.

## 2.0.0 development previews

### Development preview 3

- Replaced the previous arrow artwork with an original SVG while retaining the blue-to-green tile.
- Updated the Home and Send screenshots with the new icon and synthetic data.

### Development preview 2

- Added an English user guide and a separate French guide.
- Bounded receiver memory for incomplete batches while retaining filename conflict reporting.
- Added checks for extracted Debian package contents, version metadata and the canonical launcher.

### Development preview 1

- Added `tailshare update` for the managed per-user application, receiver, Nautilus extension and GNOME Shell panel. The upgrade retains the original migration snapshot and can recover an interrupted update.
- Aligned the application ID used by the main window, Nautilus recipient picker and progress window with the installed desktop entry.
- Made history reads passive, deferred hidden GTK lists and reduced duplicate Tailscale status calls.
- Bounded progress updates for standalone sends and serialized large thumbnail decodes within each app process.
- Centralized version metadata and added reproducible DEB builds and local checks for the GitHub Actions workflow.

## 1.9.6

- Bundled the approved white-arrow logo on a blue-to-green gradient for the application and dock.
- Shipped a local Debian package and an explicit per-user installer with migration, UI update, rollback and uninstall.
- Added a French/English language preference for the app and integrations. Existing history and raw diagnostics retain their original language.

## 1.9 security and migration work

- Rechecked recipient eligibility before sending and filtered personal IPv4 Tailscale peers.
- Hardened file selection, ZIP preparation, journal permissions and received-file actions.
- Added managed-file fingerprints and a migration snapshot for rollback and uninstall.

## 1.8 series

| Version | Changes |
| --- | --- |
| 1.8.4 | Guided Android setup, keyboard shortcuts and an option to disable periodic history refresh. |
| 1.8.3 | Recipient cards, favourites, per-device counts, optional outgoing previews and compact history. |
| 1.8.2.1 | Added a preference for enabling and disabling thumbnails. |
| 1.8.2 | Integrated transfer progress into the main window, refreshed history while the window was active and added received-image previews. |
| 1.8.1 | Refined the unified Libadwaita interface, including navigation, connection status and the text editor. |

For the original 1.8 installation and migration notes, see `README.md` at tag `v1.9.6`.
