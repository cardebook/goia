# V34 — 3D locale sur CPU

La V34 conserve les workflows V33 et ajoute un parcours borné sur CPU :

- **DirectorForge 3D** prépare les tâches ci-dessous et conserve plans, logs,
  contrôles SHA-256, états et résultats. Une demande simple de décor western,
  parc ou rue peut être orientée depuis `music_director.py`. Le plan de ce
  parcours est basé sur des règles et des modèles procéduraux ; il ne constitue
  pas une compréhension universelle par Qwen.
- **MeshForge / BlenderForge** importent un GLB dans Blender, vérifient le
  nombre de sommets, faces, arêtes ouvertes ou non-manifold, UV et matériaux,
  soudent les doublons très proches, suppriment les dégénérescences, recalculent
  les normales et exportent un nouveau GLB, sans modifier l'original. Les
  options de lissage géométrique et de simplification sont facultatives ; elles
  peuvent changer le modèle et doivent être inspectées. Un maillage riggé ou
  animé est refusé. Les couleurs par sommet sont prises en compte pour l'aperçu.
- **EnvironmentForge** fabrique dans Blender des décors procéduraux statiques
  limités à parc, rue et western avec matériaux, éclairage et caméra. Ce sont
  des bases illustratives, pas des reconstitutions de lieux réels.
- Le parcours **image → TripoSR CPU → Blender → GLB** appelle le vrai lanceur
  TripoSR V24 dans son environnement séparé, puis le nettoyeur ; il conserve
  aussi le GLB brut. Résolutions disponibles : 64–128 dans le lanceur existant.
  L'option `"texture":true` calcule une texture UV TripoSR sur CPU via
  xatlas et un contexte EGL logiciel, puis l'intègre au GLB. Elle exige les
  dépendances CPU et EGL compatibles ; l'échec bloque la tâche, sans remplacer
  discrètement la texture. La matière reçoit une rugosité simple, pas une
  estimation physiquement exacte de tous les matériaux.
- **Stable Fast 3D** : adaptateur expérimental CPU seulement, sans poids ni
  téléchargement inclus et **sans essai réel de génération dans cette V34**.
  Il nécessite une installation compatible séparée, le modèle officiel local,
  son SHA-256, et une image PNG détourée avec transparence. Les poids sont à
  accès conditionnel. La licence Stability AI Community s'applique, y compris
  ses conditions pour les usages commerciaux et l'attribution ; elle n'est pas
  équivalente à une licence MIT. Ne jamais affirmer que le modèle est installé
  ou fonctionne si ce n'est pas vérifié.

`TRELLIS` n'est pas exécuté par ce parcours CPU : sa documentation officielle
demande un GPU NVIDIA avec au moins 16 Go. La licence Hunyuan3D 2.0 consultée
exclut notamment l'Union européenne de son territoire. Ne pas activer ou
présenter ces moteurs comme disponibles sur CPU dans cette version.

## Configuration locale

Compléter `CONFIG.example.json` avec les chemins réels. `inputs_root` est un
dossier privé accessible à l'API locale ; les noms de fichiers passés dans une
tâche sont relatifs à ce dossier. `blender` doit désigner l'exécutable Blender.
Les moteurs de modèles utilisent leurs propres Python et poids ; la simple
présence d'un chemin ne prouve pas une installation utilisable. Aucun média
n'est envoyé à GitHub ou à un autre service. Pour TripoSR, suivre
`animation-studio/TRIPOSR_CPU.md`.

## Exécution directe

Créer un JSON de tâche puis utiliser un dossier de sortie qui n'existe pas :

```json
{"kind":"environment","request":"Un décor 3D western avec une rue"}
```

```bash
python skills/director-forge/forge3d.py --task tache.json --config config.json --output nouveau_projet
```

Autres tâches acceptées :

```json
{"kind":"mesh_cleanup","source":"objet.glb","smooth_shading":true,"smooth_iterations":1}
```

```json
{"kind":"image_to_3d","source":"reference.png","backend":"triposr"}
```

Avec texture UV CPU :

```json
{"kind":"image_to_3d","source":"reference.png","backend":"triposr","texture":true}
```

La même forme accepte `"backend":"sf3d"` uniquement si la licence est
acceptée et que `sf3d_license_accepted`, le code, Python, les poids et leur
empreinte ont été configurés par l'administrateur. Une erreur ne déclenche
aucun remplacement silencieux par un autre moteur.

`scene.glb` ou `asset.glb` est le résultat principal ; `scene.blend`,
`preview.png`, `report.json`, `plan.json` et les logs conservent les preuves et
permettent la reprise. Pour une reconstruction, `source.glb` garde le résultat
avant traitement. L'aperçu n'est pas une certification artistique et le
maillage reste statique. Le nettoyage ne restaure pas l'anatomie ni les détails
invisibles de la référence ; il ne garantit pas de topologie idéale, rig,
animation, matériaux PBR ou niveau cinéma.

## API locale

L'API authentifiée sur `127.0.0.1` garde les requêtes V33 `{"request":"..."}`.
Elle accepte également `{"task":{...}}` avec l'une des tâches ci-dessus via
`POST /v1/jobs`. `GET /v1/jobs/{id}` renvoie l'état, `/result` le GLB contrôlé,
et `/artifacts/glb`, `/artifacts/blend`, `/artifacts/preview`,
`/artifacts/report` ou `/artifacts/raw_glb` les fichiers disponibles. Les
empreintes sont vérifiées au téléchargement. Une seule tâche est exécutée à
la fois. Ne pas exposer le serveur tel quel sur Internet.

Sources : https://github.com/VAST-AI-Research/TripoSR ;
https://github.com/Stability-AI/stable-fast-3d ;
https://github.com/microsoft/TRELLIS ;
https://github.com/Tencent-Hunyuan/Hunyuan3D-2/blob/main/LICENSE .
