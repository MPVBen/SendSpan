# SendSpan 2.0 development audit

The baseline is commit `cb0851f`, tag `v1.9.6`. The 57 baseline tests passed. Python compilation, Bash and JavaScript syntax, the GSettings schema and the 1.9.6-1 DEB were checked. Desktop validation reported two main menu categories. The package was approximately 49.6 kB.

| Priority | Area | Baseline finding and follow-up |
| --- | --- | --- |
| P0 | Upgrades | The Debian launcher runs system modules. Nautilus, GNOME Shell and systemd run per-user copies. `update-ui` refreshed four files. Add a recoverable full upgrade using managed-file fingerprints and preserve the original snapshot. |
| P0 | Launchers and dock | The legacy personal launcher points to `/usr/bin/tailshare` even after source setup. The Nautilus picker and progress window each use a different GTK ID. Align the IDs with `io.github.tailshare.Desktop` and check old pinned entries on GNOME 50. |
| P1 | Journal and refresh | Each GTK read opens SQLite for writing and runs schema DDL. Status and manual refreshes rebuild the history lists, including hidden views. Refreshes requested during an active read are discarded, including after clearing the journal. Make reads passive, defer hidden views and keep pending explicit refreshes. |
| P1 | Subprocesses and threads | The app runs `tailscale status --json` twice per device refresh. Standalone Nautilus sends repeat discovery and can enqueue one GTK event per PTY line. Reuse a single snapshot per refresh, bound updates and retain the send-time recipient check. |
| P2 | Memory and previews | Each window caches up to 64 textures and has two workers. Images up to 50 megapixels may be decoded at full size before downscaling. Repeated preference changes can leave invalidated tasks waiting. Measure by format and preserve the rendering and limits. |
| P2 | Receiver and file handling | File type, path and suffix checks precede desktop actions. The text-based Taildrop output and mutable paths remain limits. The fallback notification is synchronous while three interactive notifications are active. Folder actions can resolve `xdg-user-dir` on the GTK thread. |
| P2 | Packaging and distribution | The package has no privileged maintainer scripts. It copied source directories recursively and duplicated version data across components. Scope packaged data, verify metadata and add CI. Public distribution depends on the code licence and logo rights. |

`ui.py` is the main GTK entry point. `dashboard.py` and `share_text.py` retain old interfaces behind redirects. The legacy history UI in `hub.py` is unreachable through its entry point. Retain the legacy commands during migration and review the callers before removing this code.

The engine sends via Taildrop after validating a personal peer. It archives folders without compression. Text sharing is explicit and the text content stays out of SQLite. The receiver uses Taildrop's conflict renaming and falls back to a batch entry when it cannot verify a reported file. Tailscale internals and dependency vulnerabilities are outside the audit scope.

## Measurement method

The first Broadway run used GTK 4.22, a temporary home, 200 SQLite records and synthetic paths. Tailscale, systemd and `xdg-user-dir` calls were replaced by counted stubs. The baseline first run took 562 ms from import to initial load, used approximately 97 MiB RSS and spent 3.57 s on 25 manual refreshes of an unchanged history. Startup requested Tailscale status twice. Broadway creates real GTK widgets. The GNOME dock, themes, keyboard focus, extensions and live Taildrop require separate checks.

Reproduce the GTK benchmark with `/usr/bin/python3 tests/gtk_benchmark.py --page home` or `--page history`. Use `--repo PATH` for another checkout. The `--check` option verifies widget reuse, rendering on demand, accessibility labels, refresh after a file disappears and clearing history during an active read. The script runs `gtk4-broadwayd` with a disposable home.

## Development results

Medians from three paired runs on the same machine. Ready time includes imports and window construction through the initial load. Manual refreshes also check for path and metadata changes.

| Measure | 1.9.6 | 2.0.0-dev.1 |
| --- | ---: | ---: |
| Home ready | 327 ms | 227 ms |
| Home RSS | 97.2 MiB | 94.2 MiB |
| History ready | 440 ms | 363 ms |
| History RSS | 97.4 MiB | 98.3 MiB |
| 25 manual refreshes with no changes | 3.41 s | 0.15 s |
| Tailscale status calls at startup | 2 | 1 |
| Downloads folder lookups over five seconds in the foreground | 2 | 0 |
| Peak RSS when generating two 24 MP PNG thumbnails | 207 MiB | 116 MiB |

User and system CPU time over five foreground seconds ranged from 174 to 190 ms on 1.9.6 and from 159 to 177 ms on the development build. This short run includes the measurement loop and cannot establish idle GNOME CPU usage. Thumbnail tests used two synthetic images, two workers and a fresh process for each run. Image size, downscaling quality, input limits and preferences were preserved. Separate TailShare processes can each decode a large image. A single 24 MP PNG used approximately 114 MiB peak RSS in a spot check. A JPEG of the same dimensions used approximately 25 MiB.

## Receiver batch memory

A synthetic run fed 50,000 file reports to the journal without a completion marker. File parsing, SQLite and desktop notification were replaced by stubs. The baseline retained 30.3 MiB of Python allocations after the reports. The updated journal retained less than 1 KiB because it stores the count and, for a single-file batch, the file information used by notification actions. This measures the journal's allocation only. It excludes RSS, live Taildrop and the notification subprocesses.

## Verification and release gates

- Automated tests cover existing journals, SQLite concurrency, a fake PTY client, thumbnails, interrupted updates, modified local files and rollback. A separate migration used the actual `v1.9.6` installer, a disposable home, the real GSettings compiler and simulated systemd.
- The renamed desktop entry, AppStream metadata, icon and GTK windows share `io.github.mpvben.sendspan`. Users can re-pin SendSpan to replace an older TailShare favourite. The maintainer reports passing live GNOME tests. The individual dock, theme and layout outcomes were not listed. [GTK application IDs](https://docs.gtk.org/gtk4/migrating-3to4.html)
- The isolated French and English GTK checks exercise accessible labels, focus on the refresh action and navigation via the Send shortcut action. Shortcut titles are set as plain text so localized punctuation renders correctly. End-to-end keyboard and screen-reader testing on GNOME still needs a live session. [GTK accessibility](https://docs.gtk.org/gtk4/section-accessibility.html) · [Libadwaita title markup](https://gnome.pages.gitlab.gnome.org/libadwaita/doc/1-latest/property.PreferencesRow.use-markup.html)
- Local DEB builds with the same `SOURCE_DATE_EPOCH` are reproducible in the same environment. CI has read-only repository permissions. Hosted CI still needs verification. [Pinned checkout action](https://github.com/actions/checkout/commit/3d3c42e5aac5ba805825da76410c181273ba90b1)
- The maintainer reports passing GNOME tests for the development build. Component-level coverage for the desktop integrations and live Taildrop is not recorded. AppStream metadata is validated locally. Full accessibility remains open. A transfer can complete when cancellation races confirmation. Discovery already in progress has an eight-second timeout.
- The former Flaticon-derived pictogram has been replaced with an original SVG. Historical artwork remains in the private repository. The public source snapshot excludes private history. The name and licences have been approved. Release still requires explicit publication approval. [Artwork provenance](ARTWORK.md)
