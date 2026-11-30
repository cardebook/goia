# Restauration externe CPU

Les moteurs restent locaux. GitHub et les dépôts officiels servent uniquement
à récupérer les fichiers nécessaires ; ils ne reçoivent ni prompt, ni voix de
référence, ni image de production. Les téléchargements sont vérifiés par
SHA-256 et les fichiers existants différents ne sont jamais écrasés. Le réseau
et de l'espace disque sont nécessaires au premier usage.

`cpu_vault.py` restaure les versions exactes utilisées auparavant :

```bash
python skills/model-vault/cpu_vault.py triposr DOSSIER_POIDS_TRIPOSR
python skills/model-vault/cpu_vault.py dreamshaper CHEMIN/dreamshaper.gguf
python skills/model-vault/cpu_vault.py moss DOSSIER_MODELES_MOSS
python skills/model-vault/cpu_vault.py rigby DOSSIER_STUDIO_RIGBY
python skills/model-vault/cpu_vault.py supertonic NOUVEAU_DOSSIER_VOIX
python skills/model-vault/cpu_vault.py setup-blender NOUVEAU_DOSSIER_BLENDER
```

TripoSR (MIT, ~1,68 Go) et DreamShaper (CreativeML OpenRAIL-M et conditions du
modèle d'origine, ~1,63 Go) viennent des révisions Hugging Face indiquées dans
le programme. MOSS-TTS-Nano et son tokenizer audio proviennent des deux
dépôts OpenMOSS épinglés ; les 16 fichiers sont vérifiés individuellement.
Une voix de référence autorisée reste nécessaire pour le clonage. Respecter
les licences de chaque modèle et ne pas confondre une restauration réussie
avec une validation de qualité artistique.

Supertonic 3 et son runtime WebAssembly sont restaurés depuis la release
officielle Sherpa-ONNX 2.0.3 (~132 Mo à télécharger), dont l'archive et les
quatre fichiers correspondent aux empreintes du pack existant. Node.js est
nécessaire ; le modèle est soumis à la licence BigScience Open RAIL-M. Le
dossier cible doit être nouveau : aucun dossier existant n'est écrasé.

`setup-blender` récupère Blender 4.5.1 Linux x86-64 depuis le miroir officiel
NLUUG, contrôle l'empreinte du fichier exact déjà utilisé, puis l'installe dans
un nouveau dossier. Prévoir environ 375 Mo de téléchargement et davantage
d'espace pour l'extraction. Les autres plateformes utilisent leurs parcours
Blender existants.

Sur Linux x86-64, avec Python 3.12 et FFmpeg disponibles, les environnements
de test peuvent aussi être reconstruits sans les archives de la bibliothèque :

```bash
python3.12 skills/model-vault/cpu_vault.py setup-triposr DOSSIER_RUNTIME_3D
python3.12 skills/model-vault/cpu_vault.py setup-moss DOSSIER_RUNTIME_VOIX
```

L'installateur TripoSR restaure le code public exact du studio V13 depuis le
commit GitHub `f43483294bc8d22d98ab48fd82fb747101c1b79d`, ainsi que les 62
roues Python contrôlées par empreinte : PyPI, index CPU officiel PyTorch et
deux wheels conservés sur GitHub avec leurs notices et leurs sources. Il crée
un venv dédié et refuse de remplacer un environnement existant non géré. MOSS
reconstitue 10 wheels depuis PyPI. Ne pas mélanger les deux environnements.
Ce parcours a été testé sur Linux x86-64 seulement ; Windows, macOS et les
autres processeurs nécessitent un parcours adapté. Utiliser les installateurs
historiques quand les conditions système de ce parcours ne sont pas remplies.

Configurer `triposr_runtime_root`, `triposr_python`, `triposr_repo`,
`triposr_weights` et `skills_root` dans DirectorForge. La génération TripoSR
restaure le runtime si nécessaire lorsque `triposr_runtime_root` est défini,
puis les poids manquants. La génération d'image du Director restaure
DreamShaper si le fichier configuré est absent ; elle restaure aussi le runtime
ImageForge depuis GitHub si `imageforge_runtime_root` est défini. Le clonage MOSS restaure ses
poids manquants après validation de la demande. Mettre `auto_restore_cpu` à
`false` dans la configuration DirectorForge ou utiliser `--no-auto-restore`
avec MOSS pour travailler sans téléchargement automatique.
La génération vocale prédéfinie de DirectorForge restaure Supertonic lorsque
son dossier configuré n'existe pas encore et que le téléchargement est permis.
Pour la 3D, `blender_runtime_root` indique où installer Blender si l'exécutable
configuré est absent ; l'installation automatique est limitée à Linux x86-64.

Le moteur Rigby2D 0.6.1 et les passerelles principales de rendu CPU sont
également préservés sur GitHub. `rigby` restaure 78 fichiers vérifiés dans
`rigby_studio`, et le Director les récupère si nécessaire avant les étapes de
rig et de rendu. Node.js et FFmpeg doivent être installés. Les anciennes
productions, les décors et les autres modules optionnels ne sont pas compris
dans cette copie du moteur ; conserver leurs fichiers d'origine.

GitHub contient également les releases vérifiées déjà indiquées dans
`MODELS.json`, notamment le runtime ImageForge et plusieurs autres modèles.
Certaines ressources historiques, dont les modules optionnels Rigby, ne sont
pas encore couvertes par cette nouvelle restauration : conserver leurs copies
et ne pas annoncer une migration complète de tous les composants. Les autres
compétences, les projets et les données personnelles restent inchangés.

### Raccord Rhubarb au Director

Le paramètre `rhubarb_runtime_root` désigne un cache dédié. Si l'exécutable configuré est absent, DirectorForge restaure la release Rhubarb épinglée et vérifiée par `media_runtime.py`, puis retrouve le binaire depuis le manifeste local. Un cache géré existant est réutilisable hors ligne ; un cache non reconnu ou invalide est refusé. `auto_restore_cpu: false` interdit le téléchargement. Le master audio et les autres étapes restent inchangés. Cette modification doit passer les tests de restauration et un nouveau test réel de dialogue avant de supprimer des archives.
