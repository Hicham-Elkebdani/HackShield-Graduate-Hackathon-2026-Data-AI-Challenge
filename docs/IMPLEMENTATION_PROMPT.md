# Prompt de réalisation — VeriClaim HackShield E2

Copier ce prompt dans un agent de développement en lui donnant accès à ce dépôt.

---

Tu es un ingénieur logiciel et ML senior. Implémente dans ce dépôt un prototype **exécutable et évalué** de traitement de sinistres automobiles pour HackShield E2. Travaille sur la branche courante `BRANCH_team-89` du fork existant. Lis d'abord `README.md`, `BRIEF.md`, `ARCHITECTURE.md`, `EVALUATION.md`, `EVALUATOR_GUIDE.md`, `RESULTS_EXPECTATIONS.md`, `SUBMISSION.md`, `contracts/evidence-store.schema.json` et les fichiers sous `data/synthetic-dataset/` et `data/sample-claim/`. Ne suppose pas que le dépôt contient déjà une application.

## Objectif et périmètre

Livrer une chaîne automobile de bout en bout : réception et validation d'un dossier, extraction d'au moins deux modalités réelles (formulaire JSON et devis TXT/PDF), preuves structurées, clauses applicables, score de risque de fraude explicable, décision couverte/non couverte/indéterminée ou revue humaine, et traçabilité vérifiable. Ajouter l'analyse d'images lorsqu'un modèle et des poids valides sont disponibles. La démonstration et les quatre cas synthétiques doivent fonctionner même sans modèle de vision, clé API ni Supabase.

## Stack

- Python 3.11+, FastAPI, Pydantic, pypdf, pytest ; `jsonschema` pour vérifier la compatibilité avec le contrat fourni.
- Next.js + TypeScript + Tailwind CSS pour une interface concise : dépôt de dossier, preuves, clauses, décision, score et file de revue. Si le temps manque, préserver d'abord l'API et une démonstration locale reproductible.
- Recherche contractuelle par sections et identifiants `C-01` à `C-05`, avec recherche lexicale/BM25 si utile. Ne pas ajouter de base vectorielle pour seulement cinq clauses.
- Règles Python versionnées pour fraude, cohérence et arbitrage ; ne pas présenter le score comme une probabilité calibrée ou une preuve de fraude.
- Adaptateur optionnel Ultralytics pour charger `models/vehicle_damage/best.pt` produit par `colab/train_vehide_colab.ipynb`. Le modèle détecte des zones de dommage ; il ne détermine ni couverture ni montant de réparation.
- LiteLLM, Supabase et Langfuse sont optionnels et ne doivent pas être des prérequis de la démo de base.

## Architecture et contrats

Implémenter un coordinateur déterministe en code. Séparer les modules : ingestion/validation, extraction formulaire, extraction documents, extraction image optionnelle, EvidenceStore, recherche de clauses, fraude, cohérence, arbitre, et sortie. Les extracteurs seuls lisent les pièces brutes. L'arbitre reçoit uniquement l'EvidenceStore validé et les clauses identifiées. Tout énoncé décisif cite un `evidence_id` existant et une clause existante. Rejeter une sortie dont le schéma ou les citations sont invalides et conserver l'erreur observable. Utiliser des états explicites : `invalid_input`, `low_quality`, `extraction_failed`, `citation_invalid`, `needs_human_review`.

Prévoir un résultat JSON contenant au minimum `claim_id`, `decision`, `route`, `fraud_score`, `fraud_signals` avec références de preuve, `citations`, `confidence` avec définition documentée, `needs_human_review`, `explanation`, et `eligible_amount_eur` lorsqu'il est calculable. Appliquer la franchise uniquement à une réclamation couverte dont le devis est fiable.

Ne jamais accepter automatiquement un dossier avec pièce essentielle absente, contradiction matérielle non résolue, extraction invalide ou preuve insuffisante. Une panne du modèle de vision doit se dégrader vers `needs_human_review` ou vers une décision qui n'en dépend pas, selon des règles explicites.

## Cas obligatoires et évaluation

- `CLM-SYN-001` : `covered`, `automatic`, clauses `C-01` et `C-05`, montant éligible 1 550 EUR.
- `CLM-SYN-002` : `undetermined`, `human_review`, clause `C-03`, pièce de réparation manquante.
- `CLM-SYN-003` : `undetermined`, `fraud_review`, clause `C-04` et contradictions expliquées, sans accusation de fraude.
- `CLM-SYN-004` : `not_covered`, `automatic`, clause `C-02`.

Ajouter des tests de perturbation : suppression d'une pièce, date hors contrat, montant contradictoire, PDF illisible, sortie JSON invalide et citation inexistante. Tester l'arbitre avec les pièces brutes indisponibles. Publier un protocole distinct des quatre cas de développement ; ne pas inventer de métriques. Mesurer exactitude des décisions et du routage, taux de revue humaine, taux de citations existantes et pertinentes, erreurs par étape, latence moyenne/p95 et coût estimé. Si le modèle de vision est entraîné, rapporter sa mAP sur un jeu de test séparé et quelques erreurs visuelles. Les SVG fournis contiennent des libellés du dommage : ne pas les utiliser comme preuve de performance du modèle de vision.

## Livrables et exécution

Créer : code source structuré, dépendances verrouillées, `.env.example`, README avec commandes exactes, tests, `results/example-decision.json`, `results/evaluation.json`, et rapport PDF avec tous les points demandés dans l'e-mail du concours. Inclure les noms et e-mails de l'équipe sous forme de champs à remplir, sans inventer ces informations. Ne commiter ni secrets, ni données personnelles, ni images VehiDE non autorisées.

À la fin, **fournir des scripts réellement exécutables** :

1. `scripts/setup.ps1` pour Windows PowerShell : créer l'environnement, installer les dépendances et lancer les vérifications ; prévoir une commande distincte pour lancer l'API et l'interface.
2. `supabase/migrations/<timestamp>_initial_schema.sql` pour créer les tables nécessaires si Supabase est activé, avec clés primaires, contraintes, politiques d'accès adaptées et commentaires. Donner les commandes `supabase login`, `supabase link` et `supabase db push --remote`. Proposer le SQL Editor comme **alternative** de première installation, sans mélanger ensuite les deux méthodes sur le même projet.
3. Un mode local sans Supabase qui fonctionne immédiatement sur les données synthétiques.
4. Les commandes de tests, de démonstration et de génération du rapport PDF.

Vérifier les scripts et le chemin complet sur les quatre cas avant de conclure. Dans la réponse finale, donner les fichiers créés, les commandes à exécuter, les résultats réellement obtenus et les limites restantes. Ne pas affirmer qu'un modèle est entraîné si `best.pt` n'existe pas ou n'a pas été évalué.
