# Toward SendSpan 2.0.0

The owner validated the 1.9.6 UI, approved replacing the earlier pictogram and reports passing GNOME tests for the development build before the artwork change. Notes distinguish the owner’s live report from isolated checks.

## Milestone A — reliability, performance and accessibility
- [x] Inspect all modules and document priorities, findings and baseline measurements in AUDIT-2.0.md.
- [x] Measure startup, memory and history refresh with synthetic data. Coalesce progress, reduce status subprocesses, use passive SQLite reads and serialize large thumbnail decodes.
- [ ] Characterize worker lifetime and idle CPU on a GNOME 50 session, including repeated preference changes and panel refreshes.
- [ ] Review receiver parsing, file/path handling, recipient validation, ZIP safety and explicit open actions. Add targeted regression tests; preserve no automatic clipboard sync.
- [x] Add accessible labels and run isolated GTK checks for labels, focus and shortcut actions in French and English.
- [ ] Test complete keyboard navigation, screen readers, compact windows, high contrast and light/dark themes on GNOME. Preserve the approved appearance.
- [x] Test failure, cancellation, duplicate filenames and offline devices with synthetic input and the fake PTY client. Keep live Tailscale and GNOME checks in milestone C.

## Milestone B — upgrades and distribution
- [x] Implement the complete per-user update and verify upgrades from the v1.9.6 installer, interruptions, rollback and uninstall in disposable environments.
- [x] Share the development version across the package, app, launcher and GNOME panel.
- [x] Add a local CI workflow for unit, syntax, schema, desktop and reproducible DEB checks. Add an optional isolated GTK test. Verify the hosted workflow after authorization to send commits to GitHub.
- [x] Add AppStream metadata and verify the desktop ID, icon and licence files in the extracted DEB.
- [ ] Verify the renamed launcher and dock on a live GNOME desktop and dependency resolution on a clean target installation.
- [x] Write the English README and French guide, move release history to CHANGELOG, and add contribution, security reporting and bug-report documentation.

## Milestone C — release gates (owner approval required)
- [x] Record the reference artwork and credit Becris. [Artwork provenance](ARTWORK.md)
- [x] Replace the previous artwork with an original pictogram and prepare an isolated source export.
- [x] Apply MIT to the code and text documentation and CC BY 4.0 to the original icon.
- [ ] Review the public snapshot and confirm the trademark search before release.
- [x] Check existing use of TailShare. At least two public Tailscale-related tools use the name and provide a `tailshare` command. [maxedapps/tailshare](https://github.com/maxedapps/tailshare) · [alumican/tailshare command](https://pkg.go.dev/github.com/alumican/tailshare/cmd/tailshare)
- [x] Adopt SendSpan and the `sendspan` command. Preserve legacy per-user data and GNOME settings across migration.
- [ ] Obtain explicit owner approval for public visibility, license and release.
- [x] Record the maintainer’s successful GNOME test report for the 2.0 development build.
- [ ] Record detailed coverage for clean installation, upgrade, dock, Nautilus, panel, Taildrop and localization before release.
- [ ] Build release artifacts, checksums and release notes; create version tag and GitHub release only after approval. Keep the original v1.9.6 baseline tag unchanged.
