import {tr} from './i18n.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

export default class SendSpanExtension extends Extension {
    enable() {
        this._base = GLib.build_filenamev([GLib.get_home_dir(), '.local', 'libexec', 'airdrop-maison']);
        this._settings = this.getSettings();
        this._indicator = new PanelMenu.Button(0.0, 'SendSpan', false);
        this._icon = new St.Icon({icon_name: 'network-transmit-receive-symbolic', style_class: 'system-status-icon'});
        this._indicator.add_child(this._icon);
        this._proc = null;
        this._generation = (this._generation ?? 0) + 1;
        const menu = this._indicator.menu;
        this._status = new PopupMenu.PopupMenuItem(tr("Tailscale : vérification…"), {reactive: false});
        menu.addMenuItem(this._status);
        this._phone = new PopupMenu.PopupMenuItem(tr("Samsung : état inconnu"), {reactive: false});
        menu.addMenuItem(this._phone);
        this._receiver = new PopupMenu.PopupMenuItem(tr("Réception : état inconnu"), {reactive: false});
        menu.addMenuItem(this._receiver);
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._action(menu, tr("Ouvrir SendSpan"), () => this._script('hub.py'));
        this._action(menu, tr("Partager le presse-papiers…"), () => this._script('share_text.py', '--paste'));
        this._action(menu, tr("Fichiers reçus"), () => this._script('panel.py', 'folder'));
        this._action(menu, tr("Historique des transferts"), () => this._script('hub.py', '--history'));
        this._recent = new PopupMenu.PopupSubMenuMenuItem(tr("Derniers fichiers reçus"));
        menu.addMenuItem(this._recent);
        this._recent.menu.addMenuItem(new PopupMenu.PopupMenuItem(tr("Chargement…"), {reactive: false}));
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._action(menu, tr("Actualiser les états"), () => this._refresh());
        this._action(menu, tr("Préférences SendSpan"), () => this.openPreferences());
        this._recent.visible = this._settings.get_boolean('show-recent');
        this._settingsId = this._settings.connect('changed', () => {
            this._recent.visible = this._settings.get_boolean('show-recent');
            this._setTimer();
            this._refresh(true);
        });
        this._menuId = menu.connect('open-state-changed', (_menu, open) => { if (open) this._refresh(); });
        Main.panel.addToStatusArea(this.uuid, this._indicator);
        this._setTimer();
        this._refresh();
    }
    _action(menu, label, callback) {
        const item = new PopupMenu.PopupMenuItem(label);
        item.connect('activate', callback);
        menu.addMenuItem(item);
        return item;
    }
    _script(name, ...args) {
        try {
            const proc = Gio.Subprocess.new(['/usr/bin/python3', GLib.build_filenamev([this._base, name]), ...args], Gio.SubprocessFlags.NONE);
            proc.wait_check_async(null, (p, res) => {
                try { p.wait_check_finish(res); } catch (e) { console.warn(`SendSpan: ${e.message}`); }
            });
        } catch (e) { console.warn(`SendSpan: ${e.message}`); }
    }
    _setTimer() {
        if (this._timer) { GLib.Source.remove(this._timer); this._timer = 0; }
        if (this._settings.get_boolean('auto-refresh')) {
            this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 60, () => {
                this._refresh();
                return GLib.SOURCE_CONTINUE;
            });
        }
    }
    _refresh(force = false) {
        if (!this._indicator) return;
        if (this._proc && !force) return;
        if (this._proc) { this._proc.force_exit(); this._proc = null; }
        const generation = this._generation;
        const argv = ['/usr/bin/python3', GLib.build_filenamev([this._base, 'panel.py']), 'status'];
        if (!this._settings.get_boolean('show-recent')) argv.push('--hide-recent');
        try {
            const proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE);
            this._proc = proc;
            proc.communicate_utf8_async(null, null, (p, res) => {
                let data = null;
                try {
                    const [ok, stdout] = p.communicate_utf8_finish(res);
                    if (ok && p.get_successful()) data = JSON.parse(stdout);
                } catch (e) { console.warn(`SendSpan: ${e.message}`); }
                if (!this._indicator || generation !== this._generation || this._proc !== proc) return;
                this._proc = null;
                this._render(data);
            });
        } catch (e) { this._proc = null; this._render(null); }
    }
    _render(data) {
        const running = data?.backend === 'Running';
        this._status.label.text = running ? tr("Tailscale : connecté") : `${tr("Tailscale : ")}${data?.backend === 'Stopped' ? tr("arrêté") : tr("non connecté ou état inconnu")}`;
        const status = {online: tr("signalé en ligne"), offline: tr("signalé hors ligne"), missing: tr("non trouvé"), unknown: tr("état inconnu")};
        this._phone.label.text = `${data?.name ?? 'Samsung'} : ${status[data?.phone] ?? status.unknown}`;
        const recv = {active: 'active', inactive: 'inactive', failed: tr("en erreur"), activating: tr("démarrage"), deactivating: tr("arrêt en cours")};
        this._receiver.label.text = `${tr("Réception : ")}${recv[data?.receiver] ?? tr("état inconnu")}`;
        this._icon.icon_name = running ? 'network-transmit-receive-symbolic' : 'network-offline-symbolic';
        this._recent.menu.removeAll();
        const items = this._settings.get_boolean('show-recent') ? data?.recent ?? [] : [];
        if (!items.length) this._recent.menu.addMenuItem(new PopupMenu.PopupMenuItem(tr("Aucun fichier récent disponible"), {reactive: false}));
        for (const item of items) {
            if (!Number.isSafeInteger(item.id)) continue;
            this._action(this._recent.menu, String(item.label), () => this._script('panel.py', 'show', String(item.id)));
        }
    }
    disable() {
        this._generation = (this._generation ?? 0) + 1;
        if (this._timer) { GLib.Source.remove(this._timer); this._timer = 0; }
        if (this._settingsId) { this._settings.disconnect(this._settingsId); this._settingsId = 0; }
        if (this._menuId && this._indicator) { this._indicator.menu.disconnect(this._menuId); this._menuId = 0; }
        if (this._proc) { this._proc.force_exit(); this._proc = null; }
        this._indicator?.destroy();
        this._indicator = this._icon = this._status = this._phone = this._receiver = this._recent = this._settings = null;
    }
}
