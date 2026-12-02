#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
umask 022
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
read -r app_id version < <(python3 -B -c 'from src.sendspan_meta import APP_ID, DEB_VERSION; print(APP_ID, DEB_VERSION)')
read -r -a python_files < <(python3 -B -c 'from src.sendspan_meta import PYTHON_FILES; print(*PYTHON_FILES)')
read -r -a panel_files < <(python3 -B -c 'from src.sendspan_meta import PANEL_FILES; print(*PANEL_FILES)')
out=${1:-$PWD/sendspan_${version}_all.deb}
case "$out" in /*) ;; *) out="$PWD/$out";; esac
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT

project="$stage/usr/share/sendspan"
doc="$stage/usr/share/doc/sendspan"
install -d "$stage/DEBIAN" "$project/src" "$project/panel" "$project/panel/schemas" "$doc"
install -m 0644 packaging/control "$stage/DEBIAN/control"
install -D -m 0755 packaging/sendspan "$stage/usr/bin/sendspan"
install -D -m 0644 "packaging/$app_id.desktop" "$stage/usr/share/applications/$app_id.desktop"
install -D -m 0644 "packaging/$app_id.metainfo.xml" "$stage/usr/share/metainfo/$app_id.metainfo.xml"
install -D -m 0644 "packaging/$app_id.desktop" "$project/packaging/$app_id.desktop"
install -D -m 0644 assets/sendspan.svg "$stage/usr/share/icons/hicolor/scalable/apps/$app_id.svg"
install -D -m 0644 assets/sendspan.svg "$project/assets/sendspan.svg"
install -m 0644 install.py "$project/install.py"
for name in "${python_files[@]}"; do
  install -m 0644 "src/$name" "$project/src/$name"
done
for name in "${panel_files[@]}"; do
  install -D -m 0644 "panel/$name" "$project/panel/$name"
done
python3 -B -c 'from pathlib import Path; import sys; from src.sendspan_meta import panel_metadata; Path(sys.argv[1]).write_bytes(panel_metadata(Path("panel/metadata.json").read_bytes()))' "$project/panel/metadata.json"
# Screenshots are repository documentation assets.
sed '/^<!-- screenshots:start -->$/,/^<!-- screenshots:end -->$/d' README.md > "$doc/README.md"
install -m 0644 ARTWORK.md CHANGELOG.md CONTRIBUTING.md ROADMAP.md SECURITY.md SECURITY-REVIEW.md AUDIT-2.0.md "$doc/"
install -D -m 0644 docs/README.fr.md "$doc/docs/README.fr.md"
install -m 0644 packaging/copyright "$doc/copyright"
install -m 0644 LICENSE "$doc/LICENSE"
install -D -m 0644 LICENSES/CC-BY-4.0.txt "$doc/LICENSES/CC-BY-4.0.txt"

# No maintainer scripts touching user homes.
find "$stage" -type d -exec chmod 0755 {} +
size=$(du -sk "$stage/usr" | cut -f1)
printf 'Version: %s\nInstalled-Size: %s\n' "$version" "$size" >> "$stage/DEBIAN/control"
(cd "$stage" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
if [[ -n ${SOURCE_DATE_EPOCH:-} ]]; then
  find "$stage" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
fi
dpkg-deb --root-owner-group --build "$stage" "$out"
