# Détecteur de dommages VeriClaim

`best.pt` correspond à YOLO11n affiné sur VehiDE version 1 pendant 60 époques, avec une seule classe `damage`. Les partitions contiennent 6 000 images d’apprentissage, 300 de validation et 300 de test.

- [Notebook d’entraînement](../../colab/train_vehide_6000_60.ipynb)
- [Export des métriques](model_info.json), [historique des époques](results.csv) et [liste des partitions](partitions.json)
- [Comparaison des deux modèles sur le dossier fictif VC-SYN-029](../../results/vision.json)

Empreinte SHA-256 de `best.pt`

```text
de83f15d2a8c57269534d19758f5ac2e9efe4986139f593763aa57a177af5e77
```

Poids YOLO11n affinés à partir d’Ultralytics, sous [AGPL-3.0](LICENSE). Le [jeu de données VehiDE](https://www.kaggle.com/datasets/hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection) se télécharge séparément. Les deux photos de démonstration sont des images synthétiques générées avec ImageGen.
