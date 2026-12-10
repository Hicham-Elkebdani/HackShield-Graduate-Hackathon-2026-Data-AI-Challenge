# Démonstration VeriClaim · 7 minutes

## Préparation

- Suivre l'installation du [README](../README.md). Les cas officiels et la file de revue fonctionnent sans identifiants externes.
- Pour le passage photo, installer les [dépendances et les poids YOLO](../colab/README.md). Ouvrir les deux [photos synthétiques](../data/vision-demo/) et le [devis de démonstration](../data/sample-claim/repair-estimate.txt).
- Ouvrir [les résultats des 24 dossiers](../results/evaluation-holdout.json) et [les résultats vision](../results/vision.json).

| Temps | Action | Résultat à montrer |
| --- | --- | --- |
| 0:00–0:45 | Présenter les entrées dans **Nouveau dossier** | Saisie ou import PDF, police, devis et photos. Le PDF préremplit le formulaire et l'utilisateur confirme ou corrige les champs. |
| 0:45–2:00 | Analyser **CLM-SYN-001** | Couvert. Devis de 1 850 EUR, franchise de 300 EUR, montant éligible de 1 550 EUR. Ouvrir les citations C-01 et C-05 puis la source du montant. |
| 2:00–3:25 | Analyser **CLM-SYN-003** | Les montants et les dates se contredisent. Ouvrir C-04 et les preuves comparées. La décision oriente le dossier en revue fraude. |
| 3:25–4:15 | Analyser **CLM-SYN-002** | Demander un devis lisible. Dans la file de revue, choisir **En attente de pièces** et consigner le motif « Montant du devis à confirmer ». |
| 4:15–5:30 | Analyser un formulaire de collision avec le devis et les deux photos | Déclarer un montant de 1 850 EUR et une date d'incident du 18/11/2026. Montrer la boîte sur la portière et l'absence de boîte sur la rayure fine. Les photos sont synthétiques. |
| 5:30–7:00 | Ouvrir les résultats des deux évaluations | Montrer les 24 cas de régression. Expliquer comment les deux anciennes fausses alertes ont guidé la prise en charge des devis révisés et des remises. Mentionner les limites de l’OCR et du modèle visuel. |

La synthèse Groq, si elle est configurée, utilise les clauses déjà citées par la décision. En cas d'indisponibilité, continuer la démonstration avec les preuves et extraits affichés.
