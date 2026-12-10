# VeriClaim Hackathon

## Prototype de l'équipe

Ce fork contient une chaîne de décision automobile exécutable. Elle fonctionne sans clé API, Supabase ni modèle de vision sur les quatre dossiers synthétiques fournis. Le coordinateur valide le dossier et classe les pièces par format. Le formulaire JSON, le devis TXT/PDF et le raisonneur contrat alimentent l'EvidenceStore. Les contrôles de fraude et de cohérence y ajoutent leurs conclusions. L'arbitre reçoit uniquement ce store et y vérifie toutes les citations.

### Tester le projet en local avec un environnement virtuel Python

Depuis la racine du dépôt, utilisez Python 3.11 ou supérieur. La première installation nécessite Internet pour télécharger les dépendances et le modèle OCR français. Les quatre dossiers synthétiques s’exécutent localement sans compte ni clé API.

**Windows (PowerShell ou terminal classique)**

```powershell
python scripts/setup_local.py
.\.venv\Scripts\python.exe -m uvicorn vericlaim.api:app --host 127.0.0.1 --port 8000
```

**macOS ou Linux**

```bash
python3 scripts/setup_local.py
.venv/bin/python -m uvicorn vericlaim.api:app --host 127.0.0.1 --port 8000
```

Le script crée ou réutilise `.venv/`, installe les dépendances, vérifie leur compatibilité et lance les tests, puis l’évaluation des quatre cas fournis. Les mesures locales sont enregistrées dans `tmp/evaluation-locale/evaluation.json`. Chaque machine crée son propre environnement. Les commandes utilisent directement son interpréteur et fonctionnent sans activation.

Ouvrez `http://127.0.0.1:8000/docs`, puis essayez `GET /api/cases/CLM-SYN-001` dans Swagger. La décision attendue est `covered` avec **1 550 €** de montant éligible. Pour tester l’interface, ouvrez un deuxième terminal avec Node.js 20.9+ et npm :

```powershell
cd web
npm ci
npm run dev
```

L'interface est disponible sur `http://127.0.0.1:3000`. Elle s'ouvre sur le résultat de VC-027, un dossier de démonstration précalculé avec une photo synthétique. La décision, son motif et le risque de fraude apparaissent à côté de la photo annotée, ou au-dessus sur mobile. Les miniatures permettent de changer de vue. « Voir les justificatifs » mène aux preuves et clauses sous l’inspection. Après chaque analyse, cet écran affiche le dossier traité. En l’absence de photo, il présente les éléments extraits du devis ou de la déclaration.

Dans la barre de navigation, choisissez « Cas de démo » pour analyser un dossier fourni ou « Nouveau dossier » pour déposer le vôtre. Vous pouvez saisir la déclaration à l'écran ou importer un PDF pour préremplir les champs. Relisez et complétez le formulaire avant de lancer l'analyse. L'inspection affiche ensuite les pièces et les scores du dossier traité par l'API.

Les déclarations PDF acceptent jusqu’à 10 Mo et 20 pages. Utilisez des libellés comme `Date de l’incident : 18/11/2026`, `Type de sinistre : Collision`, `Montant déclaré : 1 850,50 €` et `Description de l’incident : Choc latéral au stationnement.`

L’API lit le texte natif des déclarations et des devis. Pour les pages scannées, PyMuPDF rend la page et Tesseract reconnaît localement le texte imprimé en français. La preuve conserve la page et la méthode de lecture (`pdf_text` ou `ocr`). Une page de devis dont la reconnaissance échoue est signalée à l’audit. Pour une déclaration illisible, l’interface permet la saisie manuelle.

Le script d’installation Windows installe aussi le modèle français. Pour mettre à jour un environnement existant, exécutez depuis la racine du dépôt puis redémarrez l’API :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/install_ocr.py
```

Le modèle officiel [tessdata_fast français](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0) est téléchargé une fois, vérifié par SHA-256 et stocké dans `models/tessdata`. La reconnaissance fonctionne ensuite hors ligne. Pour utiliser un répertoire de langues déjà installé, définissez `TESSDATA_PREFIX` sur le dossier contenant `fra.traineddata`.

Les preuves de déclaration indiquent la saisie manuelle, les valeurs extraites du PDF et les corrections. Le serveur relit le PDF lors de l'analyse et compare les valeurs aux champs validés. Les dossiers orientés en revue apparaissent dans une file de suivi. Elle conserve les vérifications à effectuer, le statut et le motif de la conclusion humaine dans le navigateur utilisé pour la démo.

La police de démonstration est préremplie et modifiable. Déposez les devis TXT/PDF et les photos JPG/PNG séparément dans « Pièces jointes », jusqu'à 10 Mo par fichier. L'API supprime les pièces déposées après le traitement.

Le coordinateur répartit les pièces entre quatre threads partagés par processus. Il attribue les identifiants dans l’ordre du dépôt et réunit toutes les extractions avant l’audit. Une pièce illisible conserve son erreur et les autres pièces restent exploitables. La lecture des documents et le décodage des photos peuvent se chevaucher. Les prédictions du modèle YOLO partagé passent une à une.

Pour les devis lisibles, VeriClaim reconnaît notamment les dates ISO ou au format jour/mois/année et les montants comme 1 850,00 €. Il vérifie les totaux trouvés sur toutes les pages et cite les pages concernées. Une date ou un total signalé mais illisible, des montants contradictoires ou un récit incompatible avec le sinistre orientent le dossier vers une revue avant toute décision automatique.

Pour la démonstration, analysez « Déclaration et devis incohérents » (`CLM-SYN-003`). La vue affiche la revue fraude et compare les montants et les dates. Dans « Preuves et clauses », sélectionnez **C-04** pour retrouver l'extrait et sa source. Si la synthèse Groq est indisponible, la décision et les preuves restent consultables.

Le [scénario de soutenance de 7 minutes](docs/DEMO.md) couvre le dossier normal, le dossier contradictoire, la revue et les deux exemples visuels.

### Tests et résultats

Le [tableau de bord d’évaluation](http://127.0.0.1:3000/evaluation) est accessible depuis la barre de navigation VeriClaim. Il s’ouvre dans un nouvel onglet pour conserver le dossier en cours. Sélectionnez le test de régression, les cas fournis ou la vision. Sur le test de régression, comparez le seuil de risque de 0,60 au routage réel en revue fraude, puis filtrez les dossiers pour examiner les classifications.

L’API lit les rapports publiés dans `results/` à chaque consultation. Après avoir relancé les commandes d’évaluation ci-dessous, cliquez sur « Actualiser les mesures ». La vue vision utilise les mesures du test VehiDE enregistrées dans `results/vision.json`.

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m vericlaim.cli evaluate
.venv\Scripts\python.exe -m vericlaim.cli evaluate-holdout
.venv\Scripts\python.exe -m vericlaim.cli demo --claim-id CLM-SYN-003
```

L'évaluation écrit `results/evaluation.json` et `results/example-decision.json`. Les quatre cas sont des **cas de développement visibles** : leurs chiffres ne mesurent pas la généralisation. Le score de fraude est une somme de signaux de revue documentés, pas une probabilité calibrée ni une preuve de fraude. La confiance de décision est un indicateur de complétude et de cohérence défini par les règles, pas une probabilité statistique.

Le [jeu d'évaluation séparé](data/evaluation/cases.json) comprend 24 dossiers inédits, avec des décisions, routes et clauses attendues fixées avant la première exécution. Le rapport [evaluation-holdout.json](results/evaluation-holdout.json) détaille les erreurs et distingue le seuil de score à 0,60 du routage réel en revue fraude. Les mesures couvrent le moteur local, de la validation à la sérialisation JSON, avec des devis TXT et PDF. La latence de l'interface, de Groq et de YOLO est hors de ce périmètre. Les cas sont synthétiques et les résultats ne mesurent pas les performances sur de vrais dossiers clients.

Une contradiction matérielle atteint le seuil de revue fraude de 0,60. Un devis de remplacement peut être retenu si le récit désigne son montant et si les dates confirment la chronologie. Une remise qui explique l’écart déclenche une revue humaine pour confirmer le montant final. Les cas EVAL-023 et EVAL-024 ont guidé cette évolution. Le benchmark de 24 dossiers sert désormais aussi de test de régression.

Quand le récit et le devis désignent explicitement des extrémités opposées du véhicule, le dossier passe en revue humaine avec les deux preuves citées. Ce contrôle couvre les zones avant et arrière des textes.

### Activer la synthèse contractuelle avec Groq

La recherche BM25 classe les clauses du contrat Markdown à partir du type de sinistre, du récit et des contrôles de cohérence. L'EvidenceStore conserve le texte, la référence et le score de recherche. Après l'arbitrage, Groq peut résumer les clauses effectivement citées. L'API vérifie la réponse JSON, les identifiants et les extraits avant d'afficher la synthèse.

1. Installez les dépendances via `.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. Si `.env` n'existe pas, copiez `.env.example` vers `.env`. Renseignez `GROQ_API_KEY` dans ce fichier. Le modèle par défaut est `openai/gpt-oss-20b`, servi par Groq.
3. Relancez `./scripts/run-api.ps1` et analysez un cas de démo. Pour un dossier déposé, cochez la synthèse dans l'interface ou envoyez `explain_contract=true` à l'API.

Si la politique PowerShell bloque le fichier de lancement, démarrez l'API directement depuis la racine du dépôt avec `.\.venv\Scripts\python.exe -m uvicorn vericlaim.api:app --host 127.0.0.1 --port 8000 --env-file .env`.

La synthèse contractuelle apparaît sous `contract_analysis`. Elle envoie les clauses citées et des faits structurés comme les dates et montants. Le formulaire propose séparément « Auditer le récit avec Groq » (`audit_story=true` dans l’API). Cette option transmet le récit et le type de sinistre au fournisseur. Le serveur vérifie l’extrait cité avant l’arbitrage et conserve le statut de l’audit dans la preuve `ev-form-description`. Un signal validé déclenche au minimum une revue humaine et conserve le score de fraude calculé par les règles. En cas de réponse invalide ou de fournisseur indisponible, les règles locales s’appliquent. Les évaluations en terminal utilisent les contrôles locaux.

### Modèle de vision optionnel

Les photos jointes sont contrôlées avant YOLO. Une faible résolution, un manque de lumière, de contraste ou de détails peut déclencher une revue. Si aucune photo ne fournit de détection, un dossier de collision avec **5 000 € ou plus** déclarés, ou sans montant de devis, requiert une inspection humaine des photos.

Pour exécuter YOLO sur des photos locales, utilisez `python scripts/setup_local.py --vision` (ou `python3` sur macOS/Linux), puis redémarrez l’API. Le dépôt fournit `models/vehicle_damage/best.pt`, entraîné avec YOLO11n pendant **60 époques** sur **6 000 images** VehiDE.

Le [notebook Colab](colab/train_vehide_6000_60.ipynb) entraîne un détecteur de classe `damage` en trois blocs de 20 époques. L’historique, les partitions et l’empreinte du fichier livré sont documentés dans la [fiche du modèle](models/vehicle_damage/README.md). Le flux documentaire reste disponible lorsque le modèle est indisponible.

Les [résultats vision](results/vision.json) présentent les métriques VehiDE ainsi que le test du dossier fictif VC-SYN-029. Sur ses deux photos, au seuil de confiance de 25 %, l’ancien poids détecte une zone sur le gros plan (28,5 %) et le poids à 60 époques ne produit aucune boîte. Les deux versions donnent **1 140 € éligibles** avec le devis cohérent et demandent une revue humaine avec le devis contradictoire. Les deux exports VehiDE ne documentent pas un test commun.

### Supabase et rapport PDF

Le [rapport public pour le jury](docs/VeriClaim_Rapport_Public_Team89.pdf) présente le protocole, la comparaison des modèles et les résultats de chacun des 24 dossiers. La version nominative se génère localement à partir de `report/team.json` pour la remise au jury.

Pour activer la sauvegarde sur un nouveau projet, appliquez les migrations avec `./scripts/apply-supabase.ps1 -ProjectRef VOTRE_PROJECT_REF`. Dans le `.env` du serveur, renseignez `SUPABASE_URL` (URL HTTPS du projet) et `SUPABASE_SERVICE_ROLE_KEY` (clé secrète serveur ou clé service_role), puis redémarrez FastAPI. Laissez les deux variables vides pour le mode local. Conservez les clés hors de Git et de l’interface.

À chaque analyse soumise par POST (dossier JSON ou dépôt de pièces), la fonction SQL `save_claim_analysis` sauvegarde ensemble le dossier et sa police dans `claims`, les preuves dans `evidence_stores` et le résultat dans `decisions`. Un même `claim_id` met à jour ces trois lignes. En cas d’échec d’enregistrement, l’API renvoie HTTP 503. Les fichiers binaires restent temporaires. La consultation des cas de démonstration par GET fonctionne en lecture seule. La file de revue du navigateur et l’exemple précalculé de l’accueil sont locaux.

Le rapport est généré à partir des résultats réels :

```powershell
if (-not (Test-Path report\team.json)) { Copy-Item report\team.example.json report\team.json }
# Renseigner le nom d'équipe enregistré, les membres et leurs e-mails dans report/team.json.
.venv\Scripts\python.exe scripts\build_report.py
```

Le PDF est créé dans `output/pdf/`. Tant que `report/team.json` n'est pas rempli, le tableau d'équipe contient des espaces réservés : ce PDF n'est pas encore prêt pour la soumission finale.

### Organisation du code

```text
vericlaim/models.py      Schémas d'entrée, de preuves et de décision
vericlaim/pipeline.py    Coordinateur et extraction formulaire/TXT/PDF
vericlaim/contract.py    Recherche BM25 dans le contrat synthétique
vericlaim/groq_rag.py   Synthèse via Groq et vérification des citations
vericlaim/checks.py      Signaux de fraude et audit de cohérence
vericlaim/arbiter.py     Décision et validation des citations depuis l'EvidenceStore
vericlaim/vision.py      Détecteur de dommages facultatif
vericlaim/api.py         API FastAPI et dépôt de pièces
vericlaim/cli.py         Démonstration et mesures
web/                     Interface Next.js
tests/                   Tests des cas fournis et perturbations
scripts/                 Installation, lancement et rapport PDF
supabase/migrations/      Schéma SQL optionnel
```

Les documents ci-dessous décrivent le sujet et les attentes d'origine du concours.

VeriClaim est un prototype de tri et d'arbitrage de sinistres d'assurance. Le systeme recoit un dossier de sinistre automobile et produit une decision traceable, un score de risque de fraude et un projet de lettre.

Ce depot est le kit de depart des equipes. Il contient le sujet, le perimetre recommande, les contrats d'echange, un dossier de demonstration et la grille d'evaluation.

## Demarrage rapide

1. Lire [BRIEF.md](BRIEF.md), puis choisir un niveau d'ambition.
2. Prendre connaissance du contrat [contracts/evidence-store.schema.json](contracts/evidence-store.schema.json).
3. Executer la chaine sur [data/sample-claim](data/sample-claim/).
4. Mesurer le resultat avec [EVALUATION.md](EVALUATION.md).
5. Pour noter les equipes, suivre [EVALUATOR_GUIDE.md](EVALUATOR_GUIDE.md).
6. Completer [SUBMISSION.md](SUBMISSION.md) avant la soutenance.
7. Pour le workflow des branches et les acces directs, suivre [COLLABORATION.md](COLLABORATION.md).
8. Pour les resultats et metriques a fournir, suivre [RESULTS_EXPECTATIONS.md](RESULTS_EXPECTATIONS.md).

## Travail demande aux equipes

Construire un prototype qui transforme un dossier de sinistre automobile en decision exploitable et verifiable.

Le prototype doit au minimum :

- recevoir et valider un dossier de sinistre ;
- analyser au moins deux modalites, par exemple formulaire + image ou formulaire + document ;
- produire des conclusions structurees dans l'EvidenceStore ;
- rechercher les clauses pertinentes du contrat et citer les preuves utilisees ;
- calculer un score de risque de fraude avec des signaux explicables ;
- prendre une decision ou orienter le dossier vers une revue humaine ;
- gerer au moins un fichier manquant, une information contradictoire ou une sortie invalide ;
- fournir une demonstration, des tests et des mesures ;
- documenter les choix techniques, les limites, la latence et le cout estime.

Les equipes peuvent choisir le niveau de base, intermediaire ou avance decrit dans [BRIEF.md](BRIEF.md). Elles doivent privilegier une chaine complete et mesuree plutot qu'une couverture superficielle de toutes les modalites.

## Dataset principal recommande

Le projet recommande **VehiDE** pour l'analyse des dommages automobiles. Il contient environ 13 945 photos haute resolution et plus de 32 000 instances annotees. La page du dataset indique une licence Apache 2.0. Les instructions de telechargement reproductibles sont dans [data/vehide/README.md](data/vehide/README.md).

Les images ne sont pas incluses dans GitHub en raison de leur taille ; chaque equipe les telecharge localement.

Le pack de cas synthetiques inclut aussi des declarations, polices, clauses de contrat et resultats attendus pour tester le flux complet : [data/synthetic-dataset/README.md](data/synthetic-dataset/README.md).



## Principes non negociables

- Les donnees de demonstration sont synthetiques : ne jamais deposer de donnees personnelles reelles.
- L'arbitre ne lit que l'EvidenceStore, jamais les pieces brutes.
- Toute affirmation de decision doit citer un `evidence_id` existant.
- Une sortie invalide doit etre rejetee explicitement et rester observable.
- Les secrets restent dans un fichier `.env` local et ne sont jamais commites.

## Structure

```text
BRIEF.md                 Sujet et objectifs
ARCHITECTURE.md          Architecture cible et flux de demo
DATASETS.md              Donnees autorisees et regles de confidentialite
EVALUATION.md            Mesures et grille de notation
SUBMISSION.md            Checklist de rendu des equipes
EVALUATOR_GUIDE.md       Procedure de notation commune
contracts/               Contrats JSON de l'interface entre agents
data/sample-claim/       Dossier synthetique de demonstration
data/synthetic-dataset/  Cas, polices et contrat synthetiques
data/vehide/             Instructions pour le dataset image principal
```

## Services optionnels

Une implementation locale est acceptable. Les services suivants sont facultatifs : un fournisseur LLM, Supabase pour la persistance et Langfuse pour la tracabilite. Les equipes doivent documenter leurs choix et les limites de leur prototype.

## Licence des donnees

Chaque equipe doit verifier la licence des jeux de donnees externes utilises et l'indiquer dans sa presentation. Le dossier `data/sample-claim` est synthetique et fourni uniquement pour la demonstration.
