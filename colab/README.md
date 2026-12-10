# Entraîner le détecteur VehiDE dans Google Colab

Ouvrir [`train_vehide_colab.ipynb`](train_vehide_colab.ipynb) dans Google Colab, activer un GPU, puis exécuter les deux cellules de code dans l'ordre. Le téléchargement du dataset utilise `kagglehub`. Si Kaggle demande une authentification, placer le jeton dans les **Secrets Colab** sous le nom `KAGGLE_API_TOKEN` et autoriser le notebook à y accéder.

Le notebook convertit les annotations VIA en boîtes YOLO pour **une seule classe `damage`**, entraîne un petit détecteur, évalue `best.pt` sur un jeu de test distinct et télécharge `vehicle_damage_model.zip`. Les limites de taille des partitions et le nombre d'époques sont réglables au début du code. La sortie `model_info.json` contient les tailles des partitions et les métriques réellement calculées.

## Variante avec 6 000 images et 60 époques

Ouvrir [le notebook en trois blocs](train_vehide_6000_60.ipynb) dans Colab, activer un GPU et exécuter les cellules de haut en bas. Le premier bloc initialise YOLO11n avec ses poids préentraînés. Les blocs suivants reprennent le même entraînement aux époques 21 et 41. Les 6 000 images servent toutes à l’apprentissage. La validation et le test utilisent chacun 300 images supplémentaires.

Autoriser le montage de Google Drive. Après une déconnexion, relancer la préparation puis les cellules des blocs dans l’ordre. Les points de reprise se trouvent dans `Mon Drive/VeriClaim/vehide_6000_60`. Après l’époque 60, exécuter la cellule d’évaluation pour télécharger `vehicle_damage_model.zip` avec `best.pt`, les métriques de test, la courbe d’apprentissage au format CSV et la liste des images par partition.

## Installer le modèle dans ce dépôt

Après avoir téléchargé l'archive sur Windows, adapter son chemin puis exécuter depuis la racine du dépôt :

```powershell
$archivePath = Join-Path $env:USERPROFILE 'Downloads\vehicle_damage_model.zip'
New-Item -ItemType Directory -Force -Path 'models\vehicle_damage' | Out-Null
Expand-Archive -LiteralPath $archivePath -DestinationPath 'models\vehicle_damage' -Force
```

L'application pourra charger les poids avec :

```python
from ultralytics import YOLO

damage_model = YOLO("models/vehicle_damage/best.pt")
result = damage_model.predict(source="photo.jpg", conf=0.25, verbose=False)[0]
for box, confidence in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist()):
    print({"label": "damage", "bbox_xyxy": box, "confidence": confidence})
```

Chaque boîte retenue doit devenir une preuve `source_type="image"` avec l'identifiant de la photo, la boîte et sa confiance. Le modèle n'est **pas** une estimation de gravité, de coût, de fraude ou de couverture. Si aucune boîte n'est trouvée, cela ne démontre pas l'absence de dommage : le résultat peut nécessiter une revue humaine.

Pour versionner `best.pt`, vérifier sa taille et les conditions de redistribution du dataset et des poids. Utiliser Git LFS si le dépôt doit contenir un fichier volumineux. Ne jamais commiter le dataset VehiDE ni le jeton Kaggle.
