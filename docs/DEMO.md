# Démonstration VeriClaim · 7 minutes

## Préparation

- Suivre l'installation du [README](../README.md). Les cas officiels et la file de revue fonctionnent sans identifiants externes.
- Pour le passage photo, installer les dépendances YOLO avec `python scripts/setup_local.py --vision`. Le dépôt contient les [poids à 60 époques](../models/vehicle_damage/README.md) et les [photos de VC-SYN-029](../data/vision-demo/).
- Ouvrir [les résultats des 24 dossiers](../results/evaluation-holdout.json) et [les résultats vision](../results/vision.json).

| Temps | Action | Résultat à montrer |
| --- | --- | --- |
| 0:00–0:45 | Présenter les entrées dans **Nouveau dossier** | Saisie ou import PDF, police, devis et photos. Le PDF préremplit le formulaire et l'utilisateur confirme ou corrige les champs. |
| 0:45–2:00 | Analyser **CLM-SYN-001** | Couvert. Devis de 1 850 EUR, franchise de 300 EUR, montant éligible de 1 550 EUR. Ouvrir les citations C-01 et C-05 puis la source du montant. |
| 2:00–3:25 | Analyser **CLM-SYN-003** | Les montants et les dates se contredisent. Ouvrir C-04 et les preuves comparées. La décision oriente le dossier en revue fraude. |
| 3:25–4:15 | Analyser **CLM-SYN-002** | Demander un devis lisible. Dans la file de revue, choisir **En attente de pièces** et consigner le motif « Montant du devis à confirmer ». |
| 4:15–5:30 | Présenter les photos du dossier VC-SYN-029 | Au seuil de 25 %, le poids précédent localisait le dommage sur le gros plan à 28,5 %. Le poids à 60 époques ne produit aucune boîte. Le dossier cohérent reste couvert avec 1 140 EUR éligibles, grâce aux autres pièces. |
| 5:30–7:00 | Ouvrir les résultats des deux évaluations | Montrer les 24 cas de régression. Expliquer comment les deux anciennes fausses alertes ont guidé la prise en charge des devis révisés et des remises. Mentionner les limites de l’OCR et du modèle visuel. |

La synthèse Groq, si elle est configurée, utilise les clauses déjà citées par la décision. En cas d'indisponibilité, continuer la démonstration avec les preuves et extraits affichés.
