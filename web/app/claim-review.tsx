"use client";

import type { FormEvent } from "react";
import type { ClaimResult } from "./claim-result";

const key = "vericlaim-review-v1";
const signalTasks: Record<string, string> = {
  amount_mismatch: "Rapprocher le montant déclaré et le devis retenu.",
  estimate_totals_conflict: "Identifier le devis à retenir et vérifier si un document en remplace un autre.",
  estimate_before_incident: "Confirmer la date du sinistre et demander un devis daté après l’incident.",
  incident_type_conflict: "Faire confirmer les circonstances et le type de sinistre.",
};

export type ReviewOutcome = "request_information" | "covered" | "not_covered";
const outcomeLabel: Record<ReviewOutcome, string> = {
  request_information: "En attente de pièces",
  covered: "Couverture confirmée",
  not_covered: "Exclusion confirmée",
};

export type ReviewTicket = {
  claimId: string;
  route: "human_review" | "fraud_review";
  tasks: string[];
  outcome?: ReviewOutcome;
  note?: string;
};

export function reviewTasks({ decision, evidence_store: store }: ClaimResult) {
  if (decision.route === "automatic") return [];
  const tasks = new Set<string>();
  for (const signal of decision.fraud_signals) {
    tasks.add(signalTasks[signal.code] ?? "Vérifier les preuves citées pour ce signal.");
  }
  for (const issue of store.consistency.issues) {
    if (issue.startsWith("Passage du récit à vérifier")) tasks.add("Faire préciser par le déclarant le passage du récit signalé dans l’audit.");
    if (issue.startsWith("Récit de l'incident")) tasks.add("Demander le récit de l’incident.");
    if (issue.startsWith("Montant du devis")) tasks.add("Demander un devis lisible indiquant le montant total.");
    if (issue.startsWith("extraction_failed:") || issue.startsWith("low_quality:")) tasks.add("Demander une nouvelle copie de la pièce illisible.");
    if (issue.startsWith("invalid_input: missing attachment")) tasks.add("Demander un nouvel envoi de la pièce manquante.");
  }
  return tasks.size ? [...tasks] : ["Vérifier les garanties de la police et la nature de l’incident."];
}

export function savedReviews(): ReviewTicket[] | null {
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? "[]");
    return Array.isArray(saved) ? saved : null;
  } catch {
    return null;
  }
}

export function saveReviews(tickets: ReviewTicket[]) {
  try {
    localStorage.setItem(key, JSON.stringify(tickets));
    return true;
  } catch {
    return false;
  }
}

export function ClaimReview({ tickets, storageError, onSave }: {
  tickets: ReviewTicket[];
  storageError: boolean;
  onSave: (claimId: string, outcome: ReviewOutcome, note: string) => void;
}) {
  function review(event: FormEvent<HTMLFormElement>, id: string) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const outcome = data.get("outcome");
    const note = String(data.get("note") ?? "").trim();
    if (typeof outcome === "string" && Object.hasOwn(outcomeLabel, outcome) && note) {
      onSave(id, outcome as ReviewOutcome, note);
    }
  }

  return <section className="workspace-section" id="revue" aria-labelledby="review-title">
    <div className="section-heading"><div>
      <h2 id="review-title">File de revue</h2>
      <p>Suivez les dossiers à examiner et consignez la décision humaine dans ce navigateur.</p>
    </div></div>
    {storageError && <p role="alert" className="notice notice-error">La sauvegarde locale est indisponible. Les changements restent visibles sur cette page.</p>}
    {tickets.length === 0 ? <p className="panel">Aucun dossier à examiner.</p> :
      <ul className="review-list">
        {tickets.map((ticket) => <li className="panel" key={ticket.claimId}>
          <div className="review-heading">
            <h3 className="mono">{ticket.claimId}</h3>
            <span className="decision-route">{ticket.outcome ? outcomeLabel[ticket.outcome] : "À examiner"}</span>
          </div>
          <p>{ticket.route === "fraud_review" ? "Revue des contradictions" : "Revue humaine"}</p>
          <ul className="review-tasks">{ticket.tasks.map((task) => <li key={task}>{task}</li>)}</ul>
          {ticket.note && <p className="review-note"><strong>Motif consigné</strong> {ticket.note}</p>}
          <details className="review-editor">
            <summary>{ticket.outcome ? "Modifier la conclusion" : "Consigner une conclusion"}</summary>
            <form key={`${ticket.outcome}-${ticket.note}`} className="review-fields" onSubmit={(event) => review(event, ticket.claimId)}>
              <label className="form-control">
                <span>Conclusion de la revue</span>
                <select className="field" name="outcome" required defaultValue={ticket.outcome ?? ""}>
                  <option value="" disabled>Choisir une conclusion</option>
                  {Object.entries(outcomeLabel).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </label>
              <label className="form-control">
                <span>Motif de la conclusion</span>
                <textarea className="field" name="note" rows={2} defaultValue={ticket.note} required maxLength={500}
                  onChange={(event) => event.currentTarget.setCustomValidity(event.target.value.trim() ? "" : "Indiquez un motif.")} />
              </label>
              <button className="button" type="submit">Enregistrer la revue</button>
            </form>
          </details>
        </li>)}
      </ul>}
  </section>;
}
