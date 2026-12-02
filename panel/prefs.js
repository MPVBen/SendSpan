import {tr} from './i18n.js';
import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';
export default class SendSpanPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const settings = this.getSettings();
        const page = new Adw.PreferencesPage({title: 'SendSpan', icon_name: 'preferences-system-symbolic'});
        const group = new Adw.PreferencesGroup({title: tr("Barre supérieure")});
        const recent = new Adw.SwitchRow({title: tr("Afficher les derniers fichiers reçus"), subtitle: tr("Affiche jusqu’à trois noms de fichiers dans le menu.")});
        const refresh = new Adw.SwitchRow({title: tr("Actualisation automatique"), subtitle: tr("Lecture des états locaux toutes les 60 secondes ; aucun ping.")});
        settings.bind('show-recent', recent, 'active', Gio.SettingsBindFlags.DEFAULT);
        settings.bind('auto-refresh', refresh, 'active', Gio.SettingsBindFlags.DEFAULT);
        group.add(recent); group.add(refresh); page.add(group); window.add(page);
    }
}
