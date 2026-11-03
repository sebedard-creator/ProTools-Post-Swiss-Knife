# Handoff - ProTools Post Swiss Knife

## Accomplissements de la journée
- **Compagnon CSV vers PTX Mac** : Sources et archive autonome dans `csv-to-ptx-mac/`. Cible Intel Monterey comme Mimetic, aucune fenêtre principale; dépôt des CSV sur l'icône, PTX à côté des CSV, noms `_02` en cas de collision, alerte sur erreur puis fermeture automatique. Génération testée sous Windows, lancement Finder et signature Apple à vérifier sur le Mac cible. Voir le README du compagnon.
- **Noms des fichiers Excel ADR** : Le formulaire demande la date d'enregistrement pour CHARACTER ORDER et TC ORDER. Les téléchargements portent un nom compact `JJ-Mois_PERSONNAGES_PROJET_CHARACTER.xlsx` ou `..._TIMECODE.xlsx`, sans année. `utils/adr_filenames.py` construit le nom depuis les pistes et le fichier source.
- **CSV vers PTX — Playback Notes Sync** : Ajout du flux qui lit l'export CSV UTF-8 de Playback Notes Sync et recrée les Clip Groups vides de 2 secondes sur les pistes du template natif. Il accepte les formats `MMSS` et `HH:MM:SS:`, et refuse les timecodes impossibles avec le numéro de ligne concerné.
- **Template et dépendance PTX** : Ajout de `pb_notes_sync_template.ptx` et verrouillage de `pt_api` à la version 1.5.1 dans `requirements.txt`.
- **Résolution de bugs sur Render** : Réglage d'un problème avec uBlock Origin et correction des extensions manquantes (`.xls`, `.xlsx`) dans `ALLOWED_EXTENSIONS` dans `app.py`.
- **Intégration de pt_api** : Remplacement complet du système de conversion "XLS vers AAF" par "XLS vers PTX". L'API `pt_api` a été liée avec succès. Le système charge `template_markers.ptx`, convertit les timecodes via `TimecodeEngine`, et ré-encode le tout en natif.
- **Hygiène du code** : Nettoyage du code mort. `aaf_generator.py` a été supprimé puisque nous utilisons exclusivement `ptx_generator.py` pour les marqueurs Excel.
- **Correction JS** : Correction d'un bug JavaScript de sélection automatique dans `index.html` qui bloquait l'utilisation des boutons radio après renommage en `xls_to_ptx`.

## État Actuel (Bugs Connus)
- Aucun bug connu sur les flux validés localement : XLS vers PTX Markers et CSV vers PTX Playback Notes Sync.
- `pt_api` est installé depuis Git dans la version 1.5.1 définie par `requirements.txt`; aucun clone local de `Y:\pt_api` n'est nécessaire.

## Prochaines étapes exactes
1. Déployer sur le serveur cloud (Render.com) via un *Commit and Push* (déjà prêt).
2. Tester les conversions XLS vers PTX et CSV vers PTX en ligne.
3. Si un nouveau format ou outil doit être ajouté, consulter `architecture.md` pour comprendre comment le lier correctement à `app.py` via un nouveau `parser` et un nouveau `generator`.
