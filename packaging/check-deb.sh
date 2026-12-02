#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

package=${1:?Usage: bash packaging/check-deb.sh PATH.deb}
version=$(dpkg-deb --field "$package" Version)
test "$(dpkg-deb --field "$package" Package)" = sendspan
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT

dpkg-deb --raw-extract "$package" "$stage"
test "$(find "$stage/DEBIAN" -mindepth 1 -maxdepth 1 -printf '%f\n' | sort)" = $'control\nmd5sums'
(cd "$stage" && md5sum --strict --status -c DEBIAN/md5sums)

project="$stage/usr/share/sendspan"
read -r app_id < <(
    python3 -B - "$project" "$version" <<'PY'
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

project = Path(sys.argv[1])
sys.path.insert(0, str(project / 'src'))
from sendspan_meta import APP_ID, DEB_VERSION, PANEL_FILES, PYTHON_FILES, VERSION

assert DEB_VERSION == sys.argv[2], 'Debian version and application version disagree'
panel = json.loads((project / 'panel/metadata.json').read_text())
assert panel['version-name'] == VERSION, 'Panel version and application version disagree'
for directory, expected in (('src', PYTHON_FILES), ('panel', PANEL_FILES)):
    base = project / directory
    actual = {file.relative_to(base).as_posix() for file in base.rglob('*') if file.is_file()}
    if actual != set(expected):
        sys.exit(f'{directory}: unexpected files {sorted(actual - set(expected))}, '
                 f'missing files {sorted(set(expected) - actual)}')
metadata = ET.parse(project.parent / 'metainfo' / f'{APP_ID}.metainfo.xml').getroot()
assert metadata.findtext('id') == APP_ID
assert metadata.findtext('launchable') == f'{APP_ID}.desktop'
assert metadata.findtext('project_license') == 'MIT'
assert metadata.find('releases/release').get('version') == VERSION
print(APP_ID)
PY
)
entry="$stage/usr/share/applications/$app_id.desktop"
icon="$stage/usr/share/icons/hicolor/scalable/apps/$app_id.svg"
desktop-file-validate "$entry"
appstreamcli validate --no-net --strict "$stage/usr/share/metainfo/$app_id.metainfo.xml"
doc="$stage/usr/share/doc/sendspan"
test -s "$doc/LICENSE"
test -s "$doc/LICENSES/CC-BY-4.0.txt"
cmp "$entry" "$project/packaging/$app_id.desktop"
cmp "$icon" "$project/assets/sendspan.svg"
grep -Fxq 'Exec=sendspan' "$entry"
grep -Fxq "Icon=$app_id" "$entry"
grep -Fxq "StartupWMClass=$app_id" "$entry"
test -x "$stage/usr/bin/sendspan"
sh -n "$stage/usr/bin/sendspan"
/usr/bin/python3 -B "$project/install.py" --help > /dev/null
glib-compile-schemas --strict --dry-run "$project/panel/schemas"
test -z "$(find "$project" \( -name arrow-source.webp -o -name __pycache__ -o -name '*.pyc' \) -print)"
printf 'SendSpan package %s passed verification.\n' "$version"
