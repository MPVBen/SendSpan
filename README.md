# SendSpan

SendSpan is a GTK 4 and Libadwaita app for sharing files, folders, text and links between your own devices with Tailscale Taildrop. It adds Nautilus actions, a GNOME Shell panel menu, automatic reception and a local transfer history. There is no separate SendSpan account or server.

[Guide en français](docs/README.fr.md) · [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md)

**Release candidate.** SendSpan is the new name for TailShare. This build is `2.0.0-rc.1` (Debian version `2.0.0~rc1-1`) and targets Ubuntu 26.04 with GNOME 50. The maintainer tested the TailShare development build on that desktop. The renamed package and migration have been checked in isolated environments. [Audit and measurements](AUDIT-2.0.md)

<!-- screenshots:start -->
## Screenshots

![SendSpan Home with synthetic transfer history](docs/screenshots/home.png)

![SendSpan Send with a fictional Android recipient](docs/screenshots/send.png)

<!-- screenshots:end -->

## Install

Install and connect Tailscale on your devices under the same account. Enable **Send Files** and verify that your Linux user can receive files. [Tailscale Taildrop guide](https://tailscale.com/docs/features/taildrop)

Build the Debian package from the repository root. Install it with APT, then run setup as your desktop user.

```sh
bash packaging/build-deb.sh
sudo apt install './sendspan_2.0.0~rc1-1_all.deb'
sendspan setup
```

Open **SendSpan** from the app menu. In **Preferences → Guided setup**, choose an Android device if you want the direct Nautilus shortcut. You can also pass `--target DEVICE_NAME` to `sendspan setup` during installation. To skip the GNOME Shell extension on a new installation with no phone selected, run `sendspan setup --defer-target --no-panel` in place of the default setup command.

Restart Nautilus with `nautilus -q`. This closes its open windows. To load the optional panel, sign out and back in if needed, then enable it if it is still disabled.

```sh
gnome-extensions enable tailshare-panel@tailshare.local
```

For a source installation with the same prerequisites already installed, use `bash install.sh --defer-target`, or supply `--target DEVICE_NAME` to select the phone during installation. Existing source installations with a managed v1.9 backup use `bash install.sh --update`.

## Upgrade an existing installation

Close the app and let transfers finish before installing the new package. Run `sendspan update` **without sudo** after APT completes. It migrates an existing managed TailShare installation and updates the per-user files used by Nautilus, GNOME Shell and the receiver. An active receiver is restarted when its Python files change. Your phone selection, preferences, history and original migration backup are retained.

The updater reports the path of any managed file that is missing or locally modified. If an upgrade was interrupted, run `sendspan update` again to recover the previous consistent state and retry. If you installed this project's old `tailshare` DEB, remove that package after confirming SendSpan works. The distinct package names allow you to remove it explicitly with `sudo apt remove tailshare`.

The per-user storage paths and the GNOME extension identifier remain compatible with existing installs. Restart Nautilus and reload the GNOME session if the panel still uses the old code. The current dock entry is `io.github.mpvben.sendspan.desktop`. Replace the old TailShare favourite by pinning SendSpan from the app menu. The upgrade removes the old managed entries.

## Use SendSpan

- **Send files and folders.** Choose items in the app or use **Send with SendSpan…** in Nautilus. Choose the recipient and confirm the transfer. Folders are sent as ZIP archives without compression.
- **Receive files.** The user service saves files in the `Taildrop` subfolder of your Downloads directory and shows a notification. You can find recent files in the Receive view or in the GNOME Shell panel.
- **Share text and links.** Open **Text & links**, enter or paste text, then choose a device and Send. SendSpan sends UTF-8 text up to 1 MiB as a file. Clipboard contents are read on request, and the text itself is kept out of the transfer history.
- **View history and previews.** History shows up to 200 recent transfers. Thumbnail settings are in **Preferences → Appearance**. Pillow (`python3-pil`) enables thumbnails. Outgoing previews are disabled by default.
- **Change language.** Choose English, French or System in **Preferences → Appearance**, then restart SendSpan. Nautilus, the receiver and the panel pick up the language after they restart. Existing history and raw diagnostics retain their original language.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| A device is missing | Refresh devices in SendSpan and verify both devices are connected under the same Tailscale account. Taildrop determines transfer eligibility. |
| Automatic reception is unavailable | Check **Preferences → Guided setup** and run `systemctl --user status taildrop.service`. An active service confirms the process is running. Send a small file to confirm delivery. |
| The Nautilus action or panel looks outdated | Run the per-user upgrade and restart Nautilus or reload GNOME. |
| An old dock icon remains | Re-pin SendSpan from the current app-menu entry. |
| Thumbnails are missing | Check Pillow and the preview settings. Unsupported files or files that have moved or been deleted use fallbacks. |

## Uninstall or restore the original migration backup

For a standard removal, run the per-user uninstaller **before** removing the Debian package.

```sh
sendspan uninstall
sudo apt remove sendspan
nautilus -q
```

The uninstaller removes managed integrations with matching fingerprints and keeps received files, history, preferences and the phone configuration. It disables the receiver and retains an original receiver unit when applicable. Restart GNOME to unload a panel extension still in memory.

Use `sendspan rollback` if you want to restore the baseline saved before your original v1.9 setup, then remove the Debian package if that baseline used a source installation. The snapshot is at `~/.local/state/tailshare/backup-v1.9`. To return to a specific installed release, keep that release's DEB and a separate copy of its personal integrations before upgrading.

## Development

See the contributor guide for the test commands and a manual GNOME test checklist. Contact the maintainers privately about potential vulnerabilities. [Contributing](CONTRIBUTING.md) · [Security reporting](SECURITY.md) · [Security review](SECURITY-REVIEW.md)

## Licence

The source code and text documentation are licensed under MIT. The original SendSpan icon is licensed under CC BY 4.0, with credit to Maxime Benonit. SendSpan is independent of Tailscale. [MIT licence](LICENSE) · [CC BY 4.0](LICENSES/CC-BY-4.0.txt) · [Artwork provenance](ARTWORK.md)
