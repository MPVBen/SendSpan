# TailShare 1.9.4 — targeted security review

Scope: Python modules, GNOME extension, per-user installer, Debian package. Static inspection, automated unit/integration tests with mocked system services. No penetration test, no dependency CVE scan, no live tailnet or GNOME test.

## Hardened in 1.9
- File transfer rechecks current personal peers at start, instead of trusting the GUI cache; filter discovery to the Tailscale IPv4 range. Taildrop remains the final authority for device authorization.
- Refuse selected paths resolving through symlinks; ZIP file opens use O_NOFOLLOW and check for regular files. This is a conservative restriction; a user with concurrently writable directories can still race directory traversal. Do not select directories being modified by untrusted processes.
- Journal refuses a symlink at the database file and at its immediate parent; file permissions set via the opened descriptor. SQLite still opens the path itself; this is not a defense against a malicious local user with write access to the same directory.
- Text is explicitly shared and not logged as contents; originals are not modified; received executable suffixes/permissions are not opened automatically. Desktop open actions remain explicit, and the receiving viewer must be kept patched.
- Subprocess arguments are arrays, not shell interpolations. The service runs as the desktop user. The package has no privileged post-install scripts and does not change VPN settings.
- Managed-file fingerprints checked before personal integration removal; backups/rollback retained during upgrades.

## Remaining limits / future review
- Tailscale and the OS are trusted dependencies; no independent cryptographic audit. Tailscale policy, administrator access, and local host compromise are outside TailShare's control.
- Tailscale receive output is text parsed; unusual filenames may fall back to batch history. The filename itself is untrusted. Do not treat successful history as a cryptographic file verification.
- Outgoing paths are validated at start, but the CLI reads files by path and cannot prevent concurrent changes. No race-free directory traversal, no content hashing end to end beyond the transport.
- History stores names, paths and metadata locally; no encryption at rest beyond the OS. Existing history is not translated. Optional thumbnails decode local image files using Pillow.
- No package signature, no package repository, no automatic updates of per-user integrations, no live installation validation on Ubuntu 26.04. Uninstallation is explicit and refuses to overwrite user modifications.
- Existing service ownership is assessed by recognizable executable path and known override. Customized systemd configurations require manual review; no general guarantee for nonstandard installations.

## 2.0 development

- The per-user upgrade compares fingerprints, rejects an unrecognized local launcher and records the previous state before replacing files. Explicit rollback refuses locally modified managed files. The local account controls its snapshots and manifests. Recovery after power loss has not been tested.
- The app and panel open the journal read-only and refuse a symlink at the database file or immediate parent. Writes create the SQLite file with private permissions. Path verification and opening SQLite are separate operations.
- Received-file actions use a single `lstat` call to distinguish regular files from links and special files. Paths can still change after validation. Verbose receive output can include filenames in the user systemd journal.
- Receive batches keep only a count and the file used for single-file notification actions. The fallback notification can still block briefly when all interactive slots are occupied.
- Package and test results are recorded in [the audit](AUDIT-2.0.md). The prior artwork stays in the private history. The public source snapshot includes the original replacement. The approved licences and artwork scope are documented in the repository. [Artwork provenance](ARTWORK.md)
