"""Generate the VeriClaim jury report from published evaluation data."""

import argparse
import json
from collections import Counter
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as RasterImage
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "output/pdf/vericlaim_hackshield_report.pdf"
REPOSITORY = "https://github.com/Hicham-Elkebdani/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge"
BRANCH = "BRANCH_team-89"
WIDTH = A4[0] - 2 * 51 - 12
INK = colors.HexColor("#172633")
MUTED = colors.HexColor("#475863")
BLUE = colors.HexColor("#124E61")
RULE = colors.HexColor("#B6C5CB")
PALE = colors.HexColor("#EEF4F5")


STYLES = {
    "kicker": ParagraphStyle("Kicker", fontName="Helvetica-Bold", fontSize=9.5, leading=14, textColor=BLUE, spaceAfter=12),
    "title": ParagraphStyle("Title", fontName="Times-Bold", fontSize=38, leading=41, textColor=INK, spaceAfter=8),
    "subtitle": ParagraphStyle("Subtitle", fontName="Times-Roman", fontSize=21, leading=25, textColor=BLUE, spaceAfter=18),
    "heading": ParagraphStyle("Heading", fontName="Times-Bold", fontSize=25, leading=29, textColor=INK, spaceAfter=16),
    "subheading": ParagraphStyle("Subheading", fontName="Helvetica-Bold", fontSize=11, leading=15, textColor=BLUE, spaceBefore=12, spaceAfter=5),
    "body": ParagraphStyle("Body", fontName="Times-Roman", fontSize=12, leading=16.5, textColor=INK, spaceAfter=8),
    "note": ParagraphStyle("Note", fontName="Helvetica", fontSize=9, leading=13, textColor=MUTED, spaceBefore=6, spaceAfter=7),
    "cell": ParagraphStyle("Cell", fontName="Helvetica", fontSize=9.6, leading=13, textColor=INK),
    "header": ParagraphStyle("Header", fontName="Helvetica-Bold", fontSize=9.6, leading=13, textColor=BLUE),
    "small": ParagraphStyle("SmallCell", fontName="Helvetica", fontSize=8.7, leading=10.7, textColor=INK),
    "code": ParagraphStyle("Code", fontName="Courier", fontSize=9, leading=13, textColor=BLUE, spaceAfter=4),
}


def pct(value, digits=1):
    return f"{value * 100:.{digits}f}".replace(".", ",") + " %"


def number(value):
    return f"{value:,}".replace(",", "\u00a0")


def euro(value):
    if value is None:
        return "s.o."
    formatted = f"{value:,.2f}" if value != int(value) else f"{value:,.0f}"
    return formatted.replace(",", "\u00a0").replace(".", ",") + " €"


def link(label, url):
    return f'<link href="{escape(url)}" color="#124E61"><u>{escape(label)}</u></link>'


def in_repo(label, path):
    return link(label, f"{REPOSITORY}/blob/{BRANCH}/{path}")


def print_photo(path):
    # The half-page print frame needs about 280 dpi, well below the original resolution.
    stream = BytesIO()
    with RasterImage.open(path) as original:
        image = original.convert("RGB")
        image.thumbnail((840, 840), RasterImage.Resampling.LANCZOS)
        image.save(stream, format="JPEG", quality=90, optimize=True)
    stream.seek(0)
    return Image(stream, width=(WIDTH - 14) / 2, height=160, kind="proportional")


def workflow():
    drawing = Drawing(WIDTH, 157)
    box_width = (WIDTH - 32) / 3
    centers = [box_width / 2, WIDTH / 2, WIDTH - box_width / 2]

    def node(x, y, width, line1, line2):
        drawing.add(Rect(x, y, width, 39, strokeColor=RULE, strokeWidth=0.65, fillColor=PALE))
        drawing.add(String(x + width / 2, y + 23, line1, fontName="Helvetica-Bold",
                           fontSize=10, fillColor=INK, textAnchor="middle"))
        drawing.add(String(x + width / 2, y + 9, line2, fontName="Helvetica",
                           fontSize=8.3, fillColor=MUTED, textAnchor="middle"))

    def arrow(x, top, end):
        drawing.add(Line(x, top, x, end + 4, strokeColor=BLUE, strokeWidth=0.8))
        drawing.add(Polygon([x - 3, end + 4, x + 3, end + 4, x, end], strokeColor=None, fillColor=BLUE))

    node(0, 116, box_width, "Déclaration", "Saisie ou PDF / OCR")
    node(centers[1] - box_width / 2, 116, box_width, "Devis", "TXT, PDF texte ou scanné")
    node(WIDTH - box_width, 116, box_width, "Photos", "Qualité et détection YOLO")
    for center in centers:
        drawing.add(Line(center, 116, center, 106, strokeColor=BLUE, strokeWidth=0.8))
    drawing.add(Line(centers[0], 106, centers[-1], 106, strokeColor=BLUE, strokeWidth=0.8))
    arrow(centers[1], 106, 94)
    node(35, 55, WIDTH - 70, "EvidenceStore", "Preuves validées, clauses BM25, audit et signaux de risque")
    arrow(centers[1], 55, 41)
    node(35, 2, WIDTH - 70, "Arbitre déterministe", "Décision motivée, citations et orientation du dossier")
    return drawing


def build(results_dir=ROOT / "results", output=REPORT, *, test_count=None, public=False):
    team_path = ROOT / ("report/team.example.json" if public else "report/team.json")
    if not team_path.is_file():
        team_path = ROOT / "report/team.example.json"
    team = json.loads(team_path.read_text(encoding="utf-8"))
    development = json.loads((results_dir / "evaluation.json").read_text(encoding="utf-8"))
    report = json.loads((results_dir / "evaluation-holdout.json").read_text(encoding="utf-8"))
    vision = json.loads((ROOT / "results/vision.json").read_text(encoding="utf-8"))
    metrics, measured = development["metrics"], report["metrics"]
    cases = report["cases"]
    count, starter_count = len(cases), development["sample_size"]
    routes = Counter(row["actual_route"] for row in cases)
    reviewed = routes["human_review"] + routes["fraud_review"]
    outcomes = {row["case"]: row for row in vision["examples"]["outcomes"]}
    cli = ".\\.venv\\Scripts\\python.exe"
    story = []

    def p(text, style="body"):
        story.append(Paragraph(text, STYLES[style]))

    def section(index, title):
        story.append(PageBreak())
        p(index, "kicker")
        p(title, "heading")

    def table(rows, fractions, *, compact=False):
        cells = [[Paragraph(str(value), STYLES["header" if i == 0 else "small" if compact else "cell"])
                  for value in row] for i, row in enumerate(rows)]
        item = Table(cells, colWidths=[WIDTH * share for share in fractions], repeatRows=1, hAlign="LEFT")
        pad = 4 if compact else 7
        item.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PALE),
            ("LINEABOVE", (0, 0), (-1, 0), 0.8, BLUE),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, RULE),
            ("LINEBELOW", (0, 1), (-1, -1), 0.35, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), pad),
            ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
        ]))
        story.append(item)

    # Cover and abstract
    p("HACKSHIELD E2  /  GRADUATE HACKATHON", "kicker")
    story.append(Spacer(1, 40))
    p("VeriClaim", "title")
    p("Analyse et décision traçable<br/>des sinistres automobiles", "subtitle")
    p("Rapport technique et expérimental  |  Décembre 2026", "note")
    story.append(Spacer(1, 12))
    if public:
        p(f"Équipe enregistrée · {escape(team['team_name'])}", "subheading")
    else:
        table([["Équipe enregistrée", "Membre", "Courriel"]] + [
            [escape(team["team_name"]), escape(member["name"]), escape(member["email"])] for member in team["members"]
        ], [0.23, 0.30, 0.47])
    p("Résumé", "subheading")
    p("VeriClaim confronte la déclaration, le devis, les photos et les clauses de la police. "
      "Le moteur conserve la provenance des preuves, applique les règles de couverture et soumet les cas ambigus "
      "ou contradictoires à un gestionnaire. L’interface rend chaque décision vérifiable à partir de ses citations.")
    p(f"Sur {count} dossiers synthétiques rejoués, {sum(row['decision_correct'] for row in cases)} décisions et "
      f"{sum(row['route_correct'] for row in cases)} orientations correspondent aux attendus. "
      f"{reviewed} dossiers sont envoyés en revue. Le détecteur YOLO11n entraîné pendant 60 époques obtient "
      f"{pct(vision['test_metrics']['map50'])} de mAP50 sur 300 images VehiDE. "
      "L’essai sur le dossier VC-SYN-029 révèle un dommage visible manqué par ce modèle.")
    p("Organisation du rapport", "subheading")
    p("1. Architecture et mise en œuvre · 2. Protocole et résultats · 3. Revue fraude et analyse d’erreurs · "
      "4. Évaluation de la vision · 5. Discussion et reproduction · Annexe A. Résultats des 24 cas", "note")
    p("Code et données synthétiques de test. " + link(f"Dépôt VeriClaim, branche {BRANCH}", f"{REPOSITORY}/tree/{BRANCH}"), "note")

    section("1  /  SYSTÈME", "Architecture et mise en œuvre")
    p("Le système reçoit un dossier automobile et sa police. L’API FastAPI valide les champs avec Pydantic. "
      "Le coordinateur lance en parallèle l’extraction des pièces indépendantes, puis réunit les résultats dans l’ordre du dépôt.")
    story.append(workflow())
    p("Figure 1. Parcours d’un dossier. Les contrôles mettent en relation des preuves structurées avant l’arbitrage.", "note")
    table([
        ["Étape", "Implémentation et sortie"],
        ["Déclaration et devis", "pypdf lit le texte natif. PyMuPDF et Tesseract reconnaissent les pages scannées en français. "
         "La méthode de lecture et la page sont enregistrées. L’utilisateur valide ou corrige les champs préremplis."],
        ["Photos", "Pillow contrôle la résolution, la lumière, le contraste et les détails. YOLO11n retourne des boîtes "
         "de dommage et des scores de confiance."],
        ["Contrat et audit", "BM25 recherche les clauses du contrat Markdown. Les règles confrontent dates, montants, versions des devis, "
         "récit et zones de réparation avant et arrière."],
        ["Décision et interface", "L’arbitre applique les règles sur l’EvidenceStore et vérifie les références de ses citations. "
         "Next.js présente les justificatifs et la file de revue."],
    ], [0.28, 0.72])
    p("Services optionnels et persistance", "subheading")
    p("Groq peut signaler un passage du récit à vérifier et produire une synthèse des clauses déjà citées. "
      "La décision repose sur les règles locales. Lorsque Supabase est configuré, une soumission POST enregistre le dossier, "
      "les preuves et la décision dans une transaction. La consultation GET d’un cas de démonstration reste en lecture seule.")

    section("2  /  ÉVALUATION DU MOTEUR", "Protocole et résultats")
    table([
        ["Source", "Périmètre et usage"],
        ["Kit officiel HackShield E2", f"{starter_count} dossiers fournis pour vérifier le parcours et comparer décisions, orientations et clauses."],
        ["Scénarios VeriClaim", f"{count} cas étiquetés, distincts des quatre cas fournis. Deux de ces cas ont servi à ajuster "
         "les règles des devis révisés et des remises. Le jeu est utilisé en régression."],
        ["VehiDE et dossier VC-SYN-029", "Images annotées issues de VehiDE pour entraîner et mesurer YOLO. Deux photos synthétiques "
         "du même véhicule pour comparer les sorties sur un dossier de démonstration."],
    ], [0.34, 0.66])
    p("Protocole d’exécution", "subheading")
    p("Les résultats sont rapprochés des étiquettes attendues après validation, extraction, arbitrage et sérialisation JSON. "
      "Quatre perturbations dérivées des cas fournis couvrent une pièce absente, un fichier manquant, un montant discordant "
      "et un événement hors période. Les erreurs de lecture sont exercées séparément dans les tests d’API.")
    table([
        ["Indicateur", f"{starter_count} cas fournis", f"{count} cas de régression"],
        ["Décisions correctes", pct(metrics["decision_accuracy"], 0), f"{sum(row['decision_correct'] for row in cases)} sur {count}"],
        ["Orientations correctes", pct(metrics["route_accuracy"], 0), f"{sum(row['route_correct'] for row in cases)} sur {count}"],
        ["Dossiers transmis en revue", pct(metrics["human_review_rate"]), f"{reviewed} sur {count} · {pct(measured['human_review_rate'])}"],
        ["Montants éligibles conformes", "s.o.", pct(measured["eligible_amount_accuracy"], 0)],
        ["Dossiers avec toutes les clauses attendues", pct(metrics["required_clause_recall"], 0), pct(measured["required_clauses_recall"], 0)],
        ["Taux de dossiers avec citation invalide", pct(metrics["invalid_citation_rate"], 0),
         pct(measured["claims_with_invalid_citations"] / count, 0)],
        ["Champs de devis exacts", "Non mesuré", f"{sum(row['correct_extracted_fields'] for row in cases)} sur {measured['estimate_fields_measured']}"],
        ["Latence moyenne / p95", f"{metrics['latency_ms_mean']:.1f} / {metrics['latency_ms_p95']:.1f} ms".replace(".", ","),
         f"{measured['latency_ms_mean']:.1f} / {measured['latency_ms_p95']:.1f} ms".replace(".", ",")],
    ], [0.50, 0.20, 0.30])
    p(f"Tableau 1. Régression locale sous Windows, Intel Core i5-8250U. {routes['automatic']} décisions automatiques, "
      f"{routes['human_review']} revues humaines et {routes['fraud_review']} revues fraude parmi les {count} cas.", "note")
    p("La latence p95 est le temps sous lequel 95 % des dossiers sont traités. Le coût estimé des appels API "
      f"sur le parcours local est de {euro(measured['api_cost_eur_per_claim'])} par dossier. Le chronométrage couvre le moteur seul. "
      "Il exclut le navigateur, le réseau, Groq et l’inférence vision. Le coût d’entraînement et le temps de revue humaine restent à mesurer.")

    section("3  /  DÉCISION ET FRAUDE", "Routage et analyse des erreurs")
    p("Le score agrège des contradictions citables. Le seuil de 0,60 déclenche une revue spécialisée pour vérifier le dossier. "
      "Sur ce jeu synthétique, la classe positive désigne les dossiers étiquetés à risque élevé.")
    matrix = [["Règle de sélection", "VP / FP / FN / VN", "Précision / rappel / F1"]]
    for label, key in [("Score au seuil de 0,60", "fraud_at_0_60"), ("Orientation effective en revue fraude", "fraud_review_route")]:
        item = measured[key]
        matrix.append([label, "{tp} / {fp} / {fn} / {tn}".format(**item),
                       " / ".join(pct(item[k], 0) for k in ("precision", "recall", "f1"))])
    table(matrix, [0.40, 0.25, 0.35])
    p("Tableau 2. VP et VN désignent les vrais positifs et vrais négatifs. FP et FN désignent les faux positifs et faux négatifs. "
      "Les cinq dossiers positifs sont des scénarios de revue, distincts de fraudes confirmées.", "note")
    p("Cas examinés", "subheading")
    table([
        ["Dossier", "Preuve et décision"],
        ["CLM-SYN-001", "Collision couverte. Le devis de 1 850 € et la franchise de 300 € donnent 1 550 € éligibles. Clauses C-01 et C-05."],
        ["EVAL-020", "Devis antérieur au sinistre. La contradiction date du devis / date déclarée est citée. Revue fraude."],
        ["EVAL-023", "Ancienne fausse alerte. Le récit désigne le devis révisé de 1 820 € et les dates établissent l’ordre des deux devis. "
         "Décision couverte, 1 520 € éligibles."],
        ["EVAL-024", "Ancienne fausse alerte. La remise rapproche les 1 500 € du devis des 1 100 € déclarés. "
         "Revue humaine pour confirmer le montant final."],
        ["VC-SYN-029", "Dans la variante scannée, le devis mentionne l’avant du véhicule et le récit l’arrière. "
         "L’OCR extrait la zone, et cette contradiction déclenche une revue humaine."],
    ], [0.24, 0.76])
    p("Portée des chiffres", "subheading")
    p("Avant le correctif, le seuil de 0,60 laissait passer trois dossiers à risque que les règles orientaient déjà en revue fraude. "
      "Les deux anciennes fausses alertes suivent désormais les orientations attendues. "
      "Comme ces cas ont guidé les règles et que le jeu contient cinq positifs, la précision et le rappel observés "
      "décrivent la régression. Une estimation hors échantillon exige de nouveaux dossiers étiquetés.")

    section("4  /  ÉVALUATION VISUELLE", "Détection des dommages sur VehiDE")
    split = vision["split_counts"]
    p(f"YOLO11n a été affiné pendant {vision['exported_history_last_epoch']} époques dans Colab avec Ultralytics {vision['ultralytics_version']}. "
      f"La classe unique <i>damage</i> localise les dommages. VehiDE v{vision['dataset_version']} fournit "
      f"{number(split['train']['images'])} images d’apprentissage, {split['val']['images']} de validation et "
      f"{split['test']['images']} de test. Les listes des partitions fournies sont disjointes par nom de fichier.")
    keys = ("map50", "map50_95", "precision", "recall")
    table([
        ["Export", "mAP50", "mAP50-95", "Précision", "Rappel"],
        ["Ancien (30 époques)"] + [pct(vision["previous_run"]["test_metrics"][k]) for k in keys],
        ["Actuel (60 époques)"] + [pct(vision["test_metrics"][k]) for k in keys],
    ], [0.36, 0.16, 0.16, 0.16, 0.16])
    p("Tableau 3. Les métriques proviennent de deux exports VehiDE. L’export ancien ne fournit pas la liste des images "
      "de test, ce qui limite la comparaison directe des scores agrégés.", "note")
    p("Comparaison à seuil identique sur VC-SYN-029", "subheading")
    photos = vision["examples"]["photos"]
    images = [print_photo(ROOT / photo["file"]) for photo in photos]
    image_table = Table([images], colWidths=[WIDTH / 2] * 2, hAlign="LEFT")
    image_table.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    story.append(image_table)
    table([
        ["Photo", "Ancien poids", "Poids à 60 époques"],
        *[[photo["label"],
           f"Une boîte à {pct(photo['previous']['confidence'])}" if photo["previous"].get("confidence") is not None else "Aucune boîte",
           f"Une boîte à {pct(photo['confidence'])}" if photo.get("confidence") is not None else "Aucune boîte"] for photo in photos],
    ], [0.34, 0.33, 0.33], compact=True)
    p("Figure 2 et tableau 4. Deux vues synthétiques du même enfoncement arrière gauche. Seuil de confiance de 25 %. "
      f"Les deux poids conduisent à {euro(outcomes['consistent']['eligible_amount_eur'])} éligibles avec le devis cohérent "
      "et à une revue humaine avec le devis scanné contradictoire.", "note")

    section("5  /  DISCUSSION ET REPRODUCTION", "Limites et résultats reproductibles")
    p("Précision des mesures", "subheading")
    p(f"Le rappel de {pct(vision['test_metrics']['recall'])} sur VehiDE limite la portée d’une prédiction vide. "
      "Le gros plan de VC-SYN-029 en fournit un exemple. Les photos complètent le contrôle des pièces et des clauses. "
      "Un essai futur devra opposer les deux poids sur les mêmes images annotées et mesurer séparément les dommages de petite taille.")
    p("La qualité du scan, la mise en page et les libellés des devis influencent l’OCR. Les 72 champs évalués couvrent "
      "des documents synthétiques connus. Des scans plus variés et des dossiers réels autorisés permettront de mesurer "
      "les erreurs d’extraction, leur impact sur la décision et le taux d’échec de chaque étape.")
    p("Évolutions apportées au kit", "subheading")
    p("Le fork ajoute l’orchestration des pièces, l’OCR avec traçage des champs, la comparaison récit/devis, "
      "le traitement des remises et devis révisés, le contrôle photo, le tableau de bord et les tests du schéma des preuves. "
      "La saisie reste possible après l’échec d’un import PDF. La file de revue est conservée dans le navigateur. "
      "Pour un usage partagé, il reste à persister les actions des gestionnaires côté serveur.")
    p("Rejouer les évaluations sur Windows", "subheading")
    for command in ("python scripts/setup_local.py", f"{cli} -m pytest -q",
                    f"{cli} -m vericlaim.cli evaluate",
                    f"{cli} -m vericlaim.cli evaluate-holdout"):
        p(escape(command), "code")
    if test_count is not None:
        p(f"Suite de vérification exécutée lors de la préparation du rapport. {test_count} tests réussis.", "note")
    p("Sources et artefacts", "subheading")
    for line in (
        "[1] Kit de démarrage HackShield E2. " + link("Dépôt des organisateurs", "https://github.com/BendaoudHamza/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge"),
        "[2] VeriClaim. " + in_repo("Scénarios annotés", "data/evaluation/cases.json") + " · " + in_repo("Métriques de régression", "results/evaluation-holdout.json"),
        "[3] VehiDE. " + link("Jeu de données Kaggle", "https://www.kaggle.com/datasets/hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection") + " · " +
        in_repo("Notebook d’entraînement", "colab/train_vehide_6000_60.ipynb"),
        "[4] Poids exportés et comparaison par photo. " + in_repo("Fiche du modèle", "models/vehicle_damage/README.md") + " · " +
        in_repo("Mesures vision", "results/vision.json"),
    ):
        p(line, "note")

    section("ANNEXE A  /  JEU DE RÉGRESSION", "Résultat des 24 dossiers")
    p("Le tableau donne le résultat obtenu pour chaque dossier. Les décisions et les orientations attendues "
      "sont disponibles dans les étiquettes du jeu de régression.", "note")
    verdicts = {"covered": "Couvert", "not_covered": "Non couvert", "undetermined": "À examiner"}
    routing = {"automatic": "Automatique", "human_review": "Revue humaine", "fraud_review": "Revue fraude"}
    rows = [["Dossier", "Scénario", "Décision", "Orientation", "Score", "Éligible"]]
    for row in cases:
        rows.append([
            row["claim_id"], escape(row["scenario"]), verdicts[row["actual_decision"]],
            routing[row["actual_route"]], f"{row['fraud_score']:.2f}".replace(".", ","),
            euro(row["actual_eligible_eur"]),
        ])
    table(rows, [0.13, 0.32, 0.15, 0.17, 0.10, 0.13], compact=True)
    p("s.o. = sans objet. Lorsqu’un dossier est soumis à une revue ou déclaré non couvert, aucun montant éligible n’est calculé.", "note")

    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(str(output), pagesize=A4, rightMargin=51, leftMargin=51, topMargin=52, bottomMargin=55,
                                 title="VeriClaim - Analyse et décision traçable des sinistres automobiles",
                                 author=team["team_name"], subject="Rapport technique et expérimental, HackShield E2")

    def page_frame(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.5)
        canvas.line(51, 41, A4[0] - 51, 41)
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(51, 26, f"VeriClaim  /  HackShield E2  /  {team['team_name']}")
        canvas.drawRightString(A4[0] - 51, 26, str(doc.page))
        canvas.restoreState()

    document.build(story, onFirstPage=page_frame, onLaterPages=page_frame)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=ROOT / "results")
    parser.add_argument("--output", type=Path, default=REPORT)
    parser.add_argument("--test-count", type=int)
    parser.add_argument("--public", action="store_true", help="Générer une version sans coordonnées personnelles.")
    args = parser.parse_args()
    build(args.results_dir, args.output, test_count=args.test_count, public=args.public)
