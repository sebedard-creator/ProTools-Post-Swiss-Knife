# Composants embarqués

- Le packaging, les audits et l'adaptation des signatures Cocoa s'inspirent de
  Mimetic, copyright (c) 2026 Sébastien Bédard, licence MIT. Le texte MIT du
  projet est copié dans `Contents/Resources/payload/licenses/PT-SK-MIT.txt`.
- Le convertisseur PT SK et son template proviennent du projet parent.
- `pt_api` 1.5.1 : source et licence de la révision
  `355420284a383b87c72be0405483b8b56265273e`, dans `payload/pt_api.py` et
  `payload/licenses/pt_api-MIT.txt`. La bibliothèque est un module remplaçable;
  aucune installation globale n'est utilisée.
- CPython portable 3.11.10, distribution python-build-standalone 20241016 :
  licences incluses dans le runtime sous Resources.
- PyObjC et PyObjC Cocoa 10.3.2 : modules et métadonnées de licence des wheels
  inclus sous `Resources/lib/python3.11/site-packages`.
- Lanceur py2app 0.28.8 : binaire précompilé, source `main.c`, métadonnées et
  licence copiés sous `Resources/Source/py2app`.
- rcodesign 0.29.0 et Pillow servent à l'assemblage sous Windows et ne sont pas
  inclus comme dépendances d'exécution de l'application.

Les versions et les empreintes des téléchargements sont dans
`assemble_windows.py`; le manifeste de chaque construction est dans
`dist/release.json`.
