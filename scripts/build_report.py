"""Build the submission PDF from measured results and team.json."""

import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "output" / "pdf" / "vericlaim_hackshield_report.pdf"


def build():
    results = ROOT / "results"
    evaluation = json.loads((results / "evaluation.json").read_text(encoding="utf-8"))
    holdout = json.loads((results / "evaluation-holdout.json").read_text(encoding="utf-8"))
    vision = json.loads((results / "vision.json").read_text(encoding="utf-8"))
    team_path = ROOT / "report" / "team.json"
    if not team_path.is_file():
        team_path = ROOT / "report" / "team.example.json"
    team = json.loads(team_path.read_text(encoding="utf-8"))
    metrics = evaluation["metrics"]
    measured = holdout["metrics"]
    vision_metrics = vision["test_metrics"]

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=22,
                              leading=26, textColor=colors.HexColor("#0B5268"), alignment=TA_CENTER, spaceAfter=18))
    styles.add(ParagraphStyle(name="SectionTitle", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12,
                              leading=15, textColor=colors.HexColor("#0B5268"), spaceBefore=15, spaceAfter=7))
    styles.add(ParagraphStyle(name="TableHeader", parent=styles["BodyText"], fontName="Helvetica-Bold", fontSize=9,
                              leading=12, textColor=colors.white))
    styles.add(ParagraphStyle(name="Caption", parent=styles["BodyText"], fontSize=8.5,
                              leading=12, textColor=colors.HexColor("#435865"), spaceBefore=6))
    styles["BodyText"].leading = 15
    styles["BodyText"].spaceAfter = 7
    normal = styles["BodyText"]
    story = []

    def p(text):
        story.append(Paragraph(text, normal))

    def heading(text):
        story.append(Paragraph(text, styles["SectionTitle"]))

    def table(rows, widths=None):
        cells = [[Paragraph(str(value), styles["TableHeader"] if index == 0 else normal) for value in row]
                 for index, row in enumerate(rows)]
        item = Table(cells, colWidths=widths, repeatRows=1, hAlign="LEFT")
        item.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B5268")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EFF5F7")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5DA")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(item)

    story.append(Paragraph("VeriClaim - HackShield E2", styles["ReportTitle"]))
    p("Prototype d'analyse des sinistres automobiles. VeriClaim confronte la déclaration et les justificatifs à la police applicable, puis affiche la décision, les pièces citées et les vérifications à effectuer par un gestionnaire.")
    heading("Équipe")
    table([["Nom d'équipe", "Membre", "E-mail"]] + [
        [escape(team["team_name"]), escape(member["name"]), escape(member["email"])] for member in team["members"]
    ], [4.0*cm, 5.2*cm, 7.2*cm])
    if team_path.name.endswith("example.json"):
        p("Compléter report/team.json avec les coordonnées de l'équipe avant de régénérer le PDF.")
    heading("1. Projet et architecture")
    p("Next.js transmet le dossier à FastAPI. Le coordinateur valide les entrées avec Pydantic. pypdf extrait le texte du devis et peut préremplir la déclaration. Le PDF de déclaration est relu au dépôt pour tracer chaque valeur confirmée ou corrigée. YOLO détecte les zones de dommage sur les photos lorsqu'il est configuré.")
    p("Les règles de cohérence comparent dates, montants, devis concurrents et récit. BM25 recherche les clauses du contrat Markdown. L'arbitre reçoit uniquement l'EvidenceStore validé et vérifie les références de ses citations. Une synthèse Groq facultative reformule les clauses déjà citées après la décision. Si Groq échoue, le résultat local reste disponible.")
    heading("2. Données et modifications du kit")
    table([
        ["Source", "Utilisation"],
        ["Kit HackShield E2", "Quatre dossiers synthétiques, polices et clauses C-01 à C-05. Comparaison aux décisions et citations attendues."],
        ["24 scénarios écrits pour VeriClaim", "Jeu distinct, avec devis texte et PDF, dossiers complets, exclusions et cas de revue. Étiquettes définies avant l'exécution."],
        ["VehiDE via Kaggle", "Apprentissage et test du détecteur de zones de dommage. Deux photos synthétiques distinctes illustrent les sorties dans l'interface."],
    ], [5.4*cm, 11.0*cm])
    p("Le fork ajoute le moteur Python, l'API, le parcours de saisie et d'import, les citations consultables, la file de revue locale, le notebook Colab, les tests, l'évaluation, les scripts PowerShell et une migration Supabase facultative.")

    story.append(PageBreak())
    heading("3. Protocole et résultats")
    p("Les quatre dossiers visibles servent à vérifier le parcours fourni. Quatre perturbations dérivées testent une pièce absente, un fichier manquant, un montant contradictoire et une date hors police. Les 24 dossiers distincts testent les décisions, le routage, la franchise, les citations et 72 champs de devis.")
    p("<b>Cas fournis.</b> CLM-SYN-001 est couvert, CLM-SYN-002 est orienté en revue humaine pour pièce manquante, CLM-SYN-003 en revue fraude et CLM-SYN-004 est exclu pour panne mécanique.")
    table([
        ["Indicateur", "4 cas fournis", "24 cas distincts"],
        ["Décisions exactes", f"{metrics['decision_accuracy']:.0%}", f"{measured['decision_accuracy']:.1%}"],
        ["Routages exacts", f"{metrics['route_accuracy']:.0%}", f"{measured['route_accuracy']:.1%}"],
        ["Orientation vers une revue", f"{metrics['human_review_rate']:.0%}", f"{measured['human_review_rate']:.0%}"],
        ["Dossiers avec toutes les clauses attendues", f"{metrics['required_clause_recall']:.0%}", f"{measured['required_clauses_recall']:.1%}"],
        ["Champs de devis extraits à l'identique", "Non mesuré", f"{measured['estimate_field_exact_match']:.0%}"],
        ["Latence locale moyenne / p95", f"{metrics['latency_ms_mean']:.1f} / {metrics['latency_ms_p95']:.1f} ms",
         f"{measured['latency_ms_mean']:.1f} / {measured['latency_ms_p95']:.1f} ms"],
    ], [8.0*cm, 4.2*cm, 4.2*cm])
    p("Aucune citation inexistante relevée. L'évaluation des clauses compare les identifiants attendus, avec vérification manuelle des exemples de soutenance. Latence du moteur local jusqu'au JSON, sur Windows, Intel Core i5-8250U. Le coût API du parcours mesuré est de 0 EUR. Navigateur, réseau, Groq, entraînement et effort humain sont hors de ce chiffrage.")
    heading("4. Revue fraude et analyse des erreurs")
    rows = [["Règle de mesure", "VP / FP / FN / VN", "Précision / rappel / F1"]]
    for label, key in [("Score ≥ 0,60", "fraud_at_0_60"), ("Routage réel en revue fraude", "fraud_review_route")]:
        fraud = measured[key]
        rows.append([label, "{tp} / {fp} / {fn} / {tn}".format(**fraud),
                     "{precision:.0%} / {recall:.0%} / {f1:.0%}".format(**fraud)])
    table(rows, [7.3*cm, 4.1*cm, 5.0*cm])
    p("<b>Décision correcte.</b> CLM-SYN-001 est couvert avec les clauses C-01 et C-05. Le devis de 1 850 EUR donne 1 550 EUR éligibles après franchise. CLM-SYN-003 part en revue fraude pour vérifier le montant et la date du devis.")
    p("<b>Erreurs corrigées.</b> Les dossiers EVAL-023 et EVAL-024 déclenchaient une revue fraude. Ils ont guidé les règles actuelles : devis révisé retenu si le montant et la chronologie concordent, remise orientée en revue humaine pour confirmation. Les 24 dossiers servent de test de régression. Le score mesure un besoin de revue.")

    story.append(PageBreak())
    heading("5. Vision et limites du prototype")
    p(f"YOLO a été entraîné dans Colab sur VehiDE pour une classe de dommage pendant {vision['exported_history_last_epoch']} époques. "
      f"Les mesures proviennent des {vision['split_counts']['test']['images']} images de test de cet export.")
    table([
        ["mAP@0,50", "mAP@0,50:0,95", "Précision", "Rappel"],
        [f"{vision_metrics['map50']:.1%}", f"{vision_metrics['map50_95']:.1%}",
         f"{vision_metrics['precision']:.1%}", f"{vision_metrics['recall']:.1%}"],
    ], [4.1*cm] * 4)
    heading("Deux photos synthétiques pour la démonstration")
    images = []
    for photo in vision["examples"]["photos"]:
        picture = Image(str(ROOT / photo["file"]), width=7.9*cm, height=5.3*cm, kind="proportional")
        images.append(picture)
    story.append(Table([images], colWidths=[8.2*cm] * 2, hAlign="LEFT"))
    table([
        [photo["label"] for photo in vision["examples"]["photos"]],
        [f"Détection avec une confiance de {photo['confidence']:.0%}." if photo.get("confidence") is not None
         else "Aucune boîte au seuil de confiance de 25 %." for photo in vision["examples"]["photos"]],
    ], [8.2*cm] * 2)
    story.append(Paragraph("Photos synthétiques du dossier VC-SYN-029. Au même seuil, le poids précédent détectait "
                           "le dommage sur le gros plan avec une confiance de 28,5 %. Le nouveau poids manque "
                           "ce dommage malgré des scores VehiDE plus élevés dans son export.", styles["Caption"]))
    heading("6. Défis, limites et suites")
    p("Le rappel visuel est faible. Les photos apportent une preuve complémentaire et une détection vide ne permet pas d'écarter un dommage. Les déclarations et devis scannés passent par un OCR français local. La netteté du scan et les libellés influencent l'extraction des champs. Le corpus synthétique couvre un nombre restreint de clauses et de formulations.")
    p("La file de revue conserve dans le navigateur les actions à effectuer, le statut et le motif saisi. Une utilisation partagée demanderait des comptes, des droits d'accès et une conservation côté serveur. Les prochaines mesures devront inclure des devis révisés, plusieurs formats de documents et un test sur des données autorisées représentatives.")
    p("Sources et reproduction dans le dépôt. Consulter data/synthetic-dataset, data/evaluation, results/evaluation.json, results/evaluation-holdout.json, results/vision.json et docs/DEMO.md.")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(str(REPORT), pagesize=(21*cm, 29.7*cm), rightMargin=2*cm, leftMargin=2*cm,
                                 topMargin=1.8*cm, bottomMargin=1.8*cm)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#607783"))
        canvas.drawString(2*cm, 1*cm, "VeriClaim - HackShield E2")
        canvas.drawRightString(19*cm, 1*cm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    print(REPORT)


if __name__ == "__main__":
    build()
