# SendSpan en français

SendSpan permet de partager des fichiers, dossiers, textes et liens entre tes appareils personnels via Tailscale Taildrop. L’application GTK 4 propose des actions Nautilus, un panneau GNOME Shell, la réception automatique et un historique local.

SendSpan succède à TailShare. La version candidate `2.0.0-rc.1` cible Ubuntu 26.04 et GNOME 50. Les essais du mainteneur sur GNOME concernent la version de développement de TailShare. Le nouveau paquet et la migration ont été vérifiés en environnement isolé. [Documentation anglaise](../README.md) · [Audit](../AUDIT-2.0.md)

## Installer ou mettre à niveau

Connecte tes appareils au même compte Tailscale, active **Send Files** et vérifie que ton compte Linux peut recevoir des fichiers. Ferme SendSpan et attends la fin des transferts en cours. [Guide officiel Taildrop](https://tailscale.com/docs/features/taildrop)

```sh
bash packaging/build-deb.sh
sudo apt install './sendspan_2.0.0~rc1-1_all.deb'
```

- **Installation neuve.** Lance `sendspan setup` sans sudo. Si tu veux ignorer le panneau et sélectionner ton téléphone plus tard, utilise `sendspan setup --defer-target --no-panel`. Le raccourci direct Nautilus se configure dans **Préférences → Configuration guidée**.
- **Mise à niveau d’une installation gérée.** Lance `sendspan update` sans sudo après APT. Les intégrations personnelles sont actualisées et le récepteur actif redémarre si ses fichiers Python ont changé. L’historique, les préférences et la sauvegarde de migration sont conservés. Une copie modifiée ou manquante est signalée par son chemin. Après une interruption, relance la même commande.
- **Installation depuis les sources.** Utilise `bash install.sh --defer-target` pour une installation neuve ou `bash install.sh --update` pour une installation gérée existante.

Relance Nautilus avec `nautilus -q`, qui ferme ses fenêtres. Si le panneau ne se recharge pas, ferme et rouvre la session GNOME. Au besoin, active-le avec `gnome-extensions enable tailshare-panel@tailshare.local`. Après migration, épingle SendSpan depuis le menu des applications pour remplacer l’ancien favori TailShare. Si tu avais installé le DEB `tailshare` de ce projet, tu peux le retirer avec `sudo apt remove tailshare` après avoir vérifié SendSpan.

## Utiliser et vérifier

- Choisis des fichiers ou dossiers, sélectionne un appareil et valide l’envoi. Les dossiers sont archivés en ZIP.
- Envoie un petit fichier depuis ton téléphone pour vérifier la réception. Le fichier apparaît dans le sous-dossier `Taildrop` de Téléchargements et dans l’historique.
- Pour envoyer du texte, ouvre **Texte et liens**, saisis ou colle le contenu puis confirme l’envoi. Le contenu n’est pas écrit dans l’historique.
- Dans **Préférences → Apparence**, choisis la langue et règle les miniatures. Pillow (`python3-pil`) permet leur affichage. Les aperçus sortants sont désactivés par défaut. Redémarre les composants pour appliquer une nouvelle langue.

## Désinstaller ou restaurer

```sh
sendspan uninstall
sudo apt remove sendspan
nautilus -q
```

Lance la désinstallation personnelle avant la suppression APT. Elle conserve les fichiers reçus, l’historique, les préférences et le choix du téléphone.

`sendspan rollback` restaure la sauvegarde de la première migration v1.9, située dans `~/.local/state/tailshare/backup-v1.9`. Pour retrouver une version installée précise, conserve son DEB et une copie de ses intégrations personnelles avant l’essai.


## Licence

Le code et la documentation textuelle sont sous licence MIT. Le pictogramme original est sous licence CC BY 4.0, avec attribution à Maxime Benonit. [MIT](../LICENSE) · [CC BY 4.0](../LICENSES/CC-BY-4.0.txt)
