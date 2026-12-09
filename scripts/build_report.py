"""Build the submission PDF from measured results and team.json."""

import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "output" / "pdf" / "vericlaim_hackshield_report.pdf"


def build():
    result_path = ROOT / "results" / "evaluation.json"
    if not result_path.is_file():
        raise FileNotFoundError("Exécuter d'abord : python -m vericlaim.cli evaluate")
    evaluation = json.loads(result_path.read_text(encoding="utf-8"))
    team_path = ROOT / "report" / "team.json"
    if not team_path.is_file():
        team_path = ROOT / "report" / "team.example.json"
    team = json.loads(team_path.read_text(encoding="utf-8"))
    metrics = evaluation["metrics"]

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=22,
                              leading=26, textColor=colors.HexColor("#0B5268"), alignment=TA_CENTER, spaceAfter=18))
    styles.add(ParagraphStyle(name="SectionTitle", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12,
                              leading=15, textColor=colors.HexColor("#0B5268"), spaceBefore=15, spaceAfter=7))
    styles.add(ParagraphStyle(name="TableHeader", parent=styles["BodyText"], fontName="Helvetica-Bold", fontSize=9,
                              leading=12, textColor=colors.white))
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

    story.append(Paragraph("VeriClaim - rapport HackShield E2", styles["ReportTitle"]))
    p("Prototype de traitement traçable de sinistres automobiles. Rapport généré à partir des résultats mesurés dans <b>results/evaluation.json</b>.")
    heading("Équipe")
    table([["Nom d'équipe", "Membre", "E-mail"]] + [[team["team_name"], x["name"], x["email"]] for x in team["members"]], [5.2*cm, 5.4*cm, 6.1*cm])
    if team_path.name.endswith("example.json"):
        p("<b>À compléter avant soumission :</b> créer report/team.json avec le nom enregistré de l'équipe et les membres/e-mails autorisés, puis régénérer ce PDF.")
    heading("1. Projet et architecture")
    p("VeriClaim reçoit une déclaration automobile et une police, vérifie les pièces, extrait les champs du formulaire et du devis TXT/PDF, puis produit un EvidenceStore typé. Un coordinateur Python enchaîne les modules. L'arbitre ne lit que les preuves structurées ; les citations absentes sont rejetées. Les dossiers incomplets ou contradictoires sont orientés vers une revue humaine.")
    p("Flux : validation > extraction formulaire/document > EvidenceStore > clauses C-01 à C-05 > fraude et cohérence > arbitrage > résultat JSON et interface. FastAPI expose l'API ; Next.js présente la décision, ses preuves et ses limites.")
    heading("2. Données, modèles et technologies")
    p("Données utilisées pour les chiffres ci-dessous : quatre dossiers et polices synthétiques fournis dans data/synthetic-dataset/, avec le devis TXT de data/sample-claim/. Les SVG sont des illustrations contenant des libellés ; ils ne servent pas à mesurer la vision.")
    p("Technologies : Python, Pydantic, FastAPI, pypdf, pytest, Next.js, TypeScript, Tailwind CSS. Recherche contractuelle par identifiant de clause. Score de fraude par règles explicites : écart de montant et devis antérieur à l'incident. Il s'agit d'un signal de revue, pas d'une probabilité calibrée.")
    p("VehiDE est prévu pour entraîner et évaluer un détecteur de zones de dommage avec le notebook Colab fourni. Aucun poids entraîné ni métrique VehiDE ne sont inclus dans ces résultats tant que le notebook n'a pas été exécuté.")
    heading("3. Modifications apportées au kit de départ")
    p("Ajout du moteur de décision, des schémas de preuve, de l'API de dépôt de dossier, d'un adaptateur de vision facultatif, de l'interface, des tests, du banc de mesures, des scripts PowerShell et d'une migration Supabase facultative.")
    heading("4. Protocole expérimental")
    p("Les quatre cas visibles du kit sont exécutés sans réglage par cas. Les décisions, routes et clauses sont comparées aux étiquettes fournies. Quatre perturbations dérivées d'un cas visible vérifient l'absence de document, un fichier absent, un écart de montant et une date hors contrat. Ce protocole ne constitue pas un test indépendant de généralisation.")
    table([["Cas", "Décision", "Route", "Clauses requises"]] + [[x["claim_id"], x["actual_decision"], x["actual_route"], "oui" if x["required_clauses_present"] else "non"] for x in evaluation["cases"]], [3.2*cm, 3.7*cm, 4.4*cm, 5.4*cm])
    heading("5. Résultats mesurés")
    table([["Mesure", "Résultat", "Portée"]]
          + [["Exactitude décision", f"{metrics['decision_accuracy']:.0%}", "4 cas visibles"],
             ["Exactitude routage", f"{metrics['route_accuracy']:.0%}", "4 cas visibles"],
             ["Taux de revue humaine", f"{metrics['human_review_rate']:.0%}", "4 cas visibles"],
             ["Citations invalides", f"{metrics['invalid_citation_rate']:.0%}", "Vérification automatique"],
             ["Fraude - précision/rappel/F1", f"{metrics['fraud_high_risk_precision']:.2f} / {metrics['fraud_high_risk_recall']:.2f} / {metrics['fraud_high_risk_f1']:.2f}", "Un seul cas positif"],
             ["Latence moyenne / p95", f"{metrics['latency_ms_mean']:.1f} / {metrics['latency_ms_p95']:.1f} ms", "Exécution locale, 4 cas"],
             ["Coût API par dossier", "0 EUR", "Mode déterministe local"]], [5.0*cm, 5.7*cm, 6.0*cm])
    p("Matrice fraude haut risque : TP={tp}, FP={fp}, FN={fn}, TN={tn}. Ces chiffres ne permettent pas d'estimer la performance réelle : un seul dossier est étiqueté haut risque.".format(**metrics["fraud_confusion"]))
    heading("6. Exemples, erreurs et faux positifs")
    p("Correct : CLM-SYN-001 est couvert avec C-01/C-05 et 1 550 EUR éligibles après une franchise de 300 EUR. CLM-SYN-003 est envoyé en revue fraude : 9 800 EUR déclarés contre 1 850 EUR au devis, daté avant l'incident. Aucune fraude n'est affirmée automatiquement.")
    p("Cas dégradés : une pièce manquante ou illisible conduit à une revue humaine ; une citation inventée est rejetée. Aucun faux positif de fraude n'apparaît dans les quatre cas visibles, mais l'échantillon est insuffisant pour conclure sur ce risque.")
    heading("7. Limites, défis et suites")
    p("La détection visuelle sur de vraies photos reste à mesurer après entraînement VehiDE. Les PDF scannés nécessitent un OCR. Le score de fraude n'est pas calibré et n'utilise pas d'historique. Les contrats synthétiques ne représentent pas la complexité des polices réelles. Le coût d'entraînement Colab et l'effort humain ne sont pas inclus dans le coût API nul.")
    p("Prochaines étapes : jeu de test indépendant plus large, revue manuelle des citations, seuils calibrés sur des labels de fraude, validation de photos réelles, OCR et mesure répétée de la latence sur matériel décrit.")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(str(REPORT), pagesize=(21*cm, 29.7*cm), rightMargin=2*cm, leftMargin=2*cm,
                                 topMargin=1.8*cm, bottomMargin=1.8*cm)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#607783"))
        canvas.drawString(2*cm, 1*cm, "VeriClaim - HackShield E2 - prototype de recherche")
        canvas.drawRightString(19*cm, 1*cm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    print(REPORT)


if __name__ == "__main__":
    build()
