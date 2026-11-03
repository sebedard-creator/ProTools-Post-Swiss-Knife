# CSV to PTX - compagnon Mac

Une application autonome à glisser-déposer, inspirée du packaging Mac de
Mimetic. **Mac Intel, macOS 12 Monterey ou ultérieur**. Le runtime Intel est
celui utilisé par Mimetic; ce build n'est pas un binaire Apple Silicon natif.

## Utilisation

1. Copier `dist/CSV-to-PTX-Mac-Intel.zip` sur le Mac et décompresser le ZIP
   sur le disque local (Bureau ou Applications, par exemple).
2. Glisser un ou plusieurs CSV sur l'icône **CSV to PTX.app** dans le Finder.
3. Les PTX apparaissent **à côté des CSV**, puis sont sélectionnés dans le
   Finder. L'application se ferme toute seule. Aucune fenêtre principale,
   serveur web, installation Python ou connexion Internet n'est nécessaire.

`Mes notes.csv` donne `Mes notes.ptx`. Si ce nom existe, le résultat s'appelle
`Mes notes_02.ptx`, puis `_03`, etc. Le CSV et les PTX existants sont préservés.
Il faut pouvoir écrire dans le dossier du CSV, y compris sur un partage réseau.
Un double-clic sur l'app permet aussi de choisir les CSV dans un sélecteur.

En cas d'erreur (CSV incompatible, timecode impossible, dossier non accessible),
une alerte indique le problème; aucun PTX partiel n'est laissé. Le traitement
des autres fichiers déposés continue après fermeture de l'alerte. Le journal
de l'app est `~/Library/Logs/CSV to PTX/app.log`.

## Première ouverture sur le Mac

Comme Mimetic, cette version utilise une signature personnelle **ad hoc**,
sans Developer ID ni notarisation. Si macOS bloque la copie téléchargée,
effectuer l'autorisation locale une fois pour cette copie : ouvrir Terminal,
taper `CSV_PTX_APP=`, glisser l'app après le signe égal, puis Entrée. Exécuter :

```bash
codesign --force --deep --sign - "$CSV_PTX_APP" &&
codesign --verify --deep --strict "$CSV_PTX_APP" &&
xattr -rd com.apple.quarantine "$CSV_PTX_APP"
```

Les conversions suivantes se font directement par glisser-déposer.

## CSV et PTX

Le convertisseur est une **copie générée à l'assemblage**, sans modification,
de `../generators/pb_notes_ptx_generator.py`. Il utilise le même template
`pb_notes_sync_template.ptx` et `pt_api` **1.5.1** à la révision épinglée
`355420284a383b87c72be0405483b8b56265273e`.

- CSV UTF-8 avec ou sans BOM, séparateur virgule, en-tête :
  `TIME CODE,MIX,DIAL,FX,STP,FOL,ADR,CON,DONE,NOTES`.
- Une catégorie cochée `X` par ligne et un texte NOTES non vide.
- Temps compact `MMSS` (`4112`) ou ancien timecode `HH:MM:SS:` (`10:41:12:`).
  `10:25:66:` est refusé avec son numéro de ligne.
- Clip Groups vides de 2 secondes, départ à 10:00:00:00.
- Pistes MIX, DIAL, SFX, STEPS, FOLEY, ADR et CONCEP selon la catégorie;
  seules les pistes utilisées sont visibles.
- Noms issus de NOTES, suffixes `(2)`, `(3)` en cas de doublons.

## Organisation et reconstruction sous Windows

```text
csv-to-ptx-mac/
  app/                     # droplet Cocoa, conversion locale, CLI et autotest
  tools/                   # audits Mach-O et signature repris de Mimetic
  tests/                   # validation du moteur embarqué et de la publication
  assemble_windows.py      # assembleur indépendant de Mimetic
  payload/                 # snapshot généré du convertisseur, API et template
  build/                   # composants vérifiés et assemblages privés
  dist/                    # ZIP livrable et manifeste release.json
```

`payload`, `build`, `dist` et les environnements sont ignorés par Git. Les
sources du compagnon sont séparées de Flask; aucune dépendance du service
n'est ajoutée. L'archive reste portable hors du dépôt et hors du disque Y:.

Depuis la racine de PT SK, avec Python 3.11 et Git :

```powershell
py -3.11 -m venv csv-to-ptx-mac/.build-venv
csv-to-ptx-mac/.build-venv/Scripts/python.exe -m pip install -r csv-to-ptx-mac/requirements-assembly.txt
csv-to-ptx-mac/.build-venv/Scripts/python.exe csv-to-ptx-mac/assemble_windows.py
```

Le builder récupère des composants précompilés aux versions et SHA256 épinglés :
CPython 3.11.10 Intel, py2app 0.28.8, PyObjC/Cocoa 10.3.2 et rcodesign 0.29.0.
Il peut réutiliser les téléchargements de Mimetic **en lecture seule**, et lire
les objets Git d'un dépôt pt_api local, sans modifier ces dépôts :

```powershell
venv/Scripts/python.exe csv-to-ptx-mac/assemble_windows.py --api-repo Y:/pt_api --cache-from Y:/Mimetic/macos-portable/build/cross-components
```

L'absence du cache Mimetic n'empêche pas la reconstruction; les fichiers
manquants sont téléchargés et vérifiés. Les sources/licences des composants
et leurs métadonnées sont incluses dans l'app. Voir [THIRD_PARTY.md](THIRD_PARTY.md).

## Validation

Préparer le payload, puis tester avec le Python Windows :

```powershell
venv/Scripts/python.exe csv-to-ptx-mac/assemble_windows.py --snapshot-only --api-repo Y:/pt_api
venv/Scripts/python.exe -m unittest discover -s csv-to-ptx-mac/tests -v
venv/Scripts/python.exe csv-to-ptx-mac/app/cli.py --self-test
```

Le manifeste `dist/release.json` contient les empreintes, le nombre de binaires
et les contrôles de signature. Les tests relisent les PTX créés pour vérifier
les pistes, positions, durées et noms; ils vérifient aussi les collisions,
les conversions concurrentes et le nettoyage après erreur.

**Les contrôles Windows ne sont pas une validation native macOS.** Après
installation sur le Mac cible, vérifier le dépôt sur l'icône, le CSV invalide,
la conservation d'un PTX existant et l'ouverture du PTX dans Pro Tools. On peut
également lancer l'autotest avec le Python embarqué (après définition de
`CSV_PTX_APP` comme ci-dessus) :

```bash
"$CSV_PTX_APP/Contents/Resources/bin/python3.11" -I -B \
  "$CSV_PTX_APP/Contents/Resources/app/cli.py" --self-test
```

Références de l'adaptation Cocoa : [événements Finder Apple](https://developer.apple.com/documentation/appkit/nsapplicationdelegate/application(_:openfile:)),
[callbacks sur le thread principal PyObjC](https://pyobjc.readthedocs.io/en/latest/api/module-PyObjCTools.AppHelper.html).
