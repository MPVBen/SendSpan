"""Shared desktop identity and version for the application and its integrations."""
import json

APP_ID = 'io.github.mpvben.sendspan'
VERSION = '2.0.0-rc.1'
DEB_VERSION = VERSION.replace('-rc.', '~rc') + '-1'


PYTHON_FILES = (
    'airdrop_maison.py',
    'dashboard.py',
    'devices.py',
    'history.py',
    'hub.py',
    'panel.py',
    'receive.py',
    'receive_actions.py',
    'send.py',
    'share_text.py',
    'sendspan_i18n.py',
    'sendspan_meta.py',
    'transfer.py',
    'ui.py',
    'ui_logic.py',
)
PANEL_FILES = (
    'extension.js',
    'i18n.js',
    'metadata.json',
    'prefs.js',
    'schemas/org.gnome.shell.extensions.tailshare-panel.gschema.xml',
)


def panel_metadata(template):
    metadata = json.loads(template)
    metadata['version-name'] = VERSION
    return (json.dumps(metadata, ensure_ascii=False, indent=2) + '\n').encode()


if __name__ == '__main__':
    print(f'SendSpan {VERSION}')
