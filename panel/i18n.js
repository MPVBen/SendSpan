import GLib from 'gi://GLib';
const EN = {
  "Tailscale : vérification…": "Tailscale: checking…",
  "Samsung : état inconnu": "Samsung: status unknown",
  "Réception : état inconnu": "Reception: status unknown",
  "Ouvrir SendSpan": "Open SendSpan",
  "Partager le presse-papiers…": "Share clipboard…",
  "Fichiers reçus": "Received files",
  "Historique des transferts": "Transfer history",
  "Derniers fichiers reçus": "Recently received files",
  "Chargement…": "Loading…",
  "Actualiser les états": "Refresh status",
  "Préférences SendSpan": "SendSpan preferences",
  "Tailscale : connecté": "Tailscale: connected",
  "arrêté": "stopped",
  "non connecté ou état inconnu": "disconnected or unknown",
  "signalé en ligne": "reported online",
  "signalé hors ligne": "reported offline",
  "non trouvé": "not found",
  "état inconnu": "status unknown",
  "active": "active",
  "inactive": "inactive",
  "en erreur": "failed",
  "démarrage": "starting",
  "arrêt en cours": "stopping",
  "Aucun fichier récent disponible": "No recent files available",
  "Barre supérieure": "Top bar",
  "Afficher les derniers fichiers reçus": "Show recently received files",
  "Affiche jusqu’à trois noms de fichiers dans le menu.": "Show up to three filenames in the menu.",
  "Actualisation automatique": "Automatic refresh",
  "Lecture des états locaux toutes les 60 secondes ; aucun ping.": "Read local status every 60 seconds; no ping.",
  "Réception : ": "Reception: ",
  "Tailscale : ": "Tailscale: "
};
export function tr(s) {
 let lang = GLib.getenv('SENDSPAN_LANG') || GLib.getenv('TAILSHARE_LANG') || '';
 if (!lang) { try { const [ok,bytes]=GLib.file_get_contents(GLib.build_filenamev([GLib.get_user_config_dir(),'tailshare','language'])); if(ok) lang=new TextDecoder().decode(bytes).trim(); } catch (_) {} }
 if (!['fr','en'].includes(lang)) lang=GLib.get_language_names()[0] || 'fr';
 return lang.toLowerCase().startsWith('en') ? (EN[s] ?? s) : s;
}
