"use client";

import { useState } from "react";
import { reviewTasks } from "./claim-review";

export type Evidence = {
  evidence_id: string;
  source_type: "form" | "image" | "pdf" | "audio" | "contract";
  source_ref: string;
  claim: string;
  confidence: number;
  attributes: Record<string, unknown>;
};

type Signal = { code: string; reason: string; weight: number; evidence_ids: string[] };
type DecisionType = "covered" | "not_covered" | "undetermined";
type Route = "automatic" | "human_review" | "fraud_review";
type Consistency = "consistent" | "ambiguous" | "inconsistent";

export type PhotoAssessment = {
  attachment_index: number;
  status: "detected" | "no_detection" | "model_unavailable" | "error";
  evidence_ids: string[];
};

export type ClaimResult = {
  decision: {
    claim_id: string;
    decision: DecisionType;
    route: Route;
    fraud_score: number;
    fraud_signals: Signal[];
    eligible_amount_eur: number | null;
    citations: string[];
    explanation: string;
    errors: string[];
  };
  evidence_store: { evidences: Evidence[]; consistency: { status: Consistency; issues: string[] } };
  photo_assessments?: PhotoAssessment[];
  contract_analysis?: {
    status: "not_configured" | "generated" | "unavailable" | "invalid_response";
    summary: string | null;
    citations: { clause_id: string; quote: string; source_ref: string }[];
  } | null;
};

export const verdicts = {
  covered: { label: "Couvert", tone: "positive" },
  not_covered: { label: "Non couvert", tone: "neutral" },
  undetermined: { label: "À examiner", tone: "review" },
};
const routes: Record<Route, string> = {
  automatic: "Décision automatique",
  human_review: "Revue humaine",
  fraud_review: "Revue fraude",
};
const consistencyLabels: Record<Consistency, string> = {
  consistent: "Cohérent",
  ambiguous: "À clarifier",
  inconsistent: "Contradictoire",
};
const sourceLabels: Record<Evidence["source_type"], string> = {
  form: "Déclaration", pdf: "Devis", contract: "Contrat", image: "Photo", audio: "Audio",
};
const clauseTitles: Record<string, string> = {
  "C-01": "Dommages par collision",
  "C-02": "Panne mécanique",
  "C-03": "Pièces justificatives",
  "C-04": "Revue des contradictions",
  "C-05": "Franchise",
};
const factTitles: Record<string, string> = {
  "ev-form-date": "Date déclarée",
  "ev-form-type": "Type d’incident",
  "ev-form-description": "Récit de l’incident",
  "ev-form-amount": "Montant déclaré",
  "ev-policy-coverage": "Garanties de la police",
  "ev-policy-dates": "Validité de la police",
  "ev-policy-deductible": "Franchise de la police",
  "ev-risk-summary": "Calcul du risque",
};
const estimateTitles: Record<string, string> = {
  amount: "Montant du devis", date: "Date du devis", zone: "Zone réparée",
};
const originLabels: Record<string, string> = {
  manual: "Saisie manuelle",
  pdf_confirmed: "Valeur extraite du PDF et confirmée",
  pdf_corrected: "Valeur extraite du PDF puis corrigée",
};
const analysisMessages = {
  not_configured: "La synthèse Groq n’est pas configurée.",
  unavailable: "La synthèse est momentanément indisponible.",
  invalid_response: "La synthèse proposée a été écartée lors de la vérification des citations.",
};
const currency = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
const frenchDate = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long", timeZone: "UTC" });

function clauseId(evidence: Evidence) {
  const id = evidence.attributes.clause_id;
  return typeof id === "string" ? id : undefined;
}

export function evidenceTitle(evidence: Evidence) {
  const id = clauseId(evidence);
  if (id) {
    const title = clauseTitles[id] ?? String(evidence.attributes.title ?? id);
    return `${id} · ${title}`;
  }
  if (factTitles[evidence.evidence_id]) return factTitles[evidence.evidence_id];
  const estimate = /^ev-doc-(amount|date|zone)-/.exec(evidence.evidence_id);
  if (estimate) return estimateTitles[estimate[1]];
  if (evidence.source_type === "image") return "Zone de dommage détectée";
  return sourceLabels[evidence.source_type];
}

export function comparableValue(evidence: Evidence) {
  const amount = evidence.attributes.amount_eur;
  if (typeof amount === "number") return currency.format(amount);
  const date = evidence.attributes.incident_date ?? evidence.attributes.estimate_date;
  if (typeof date === "string") {
    const parsed = new Date(date);
    if (!Number.isNaN(parsed.getTime())) return frenchDate.format(parsed);
  }
  return evidence.claim;
}

function Comparison({ label, items }: { label: string; items: Evidence[] }) {
  return (
    <section className="comparison" aria-label={label}>
      <h4>{label}</h4>
      <dl>
        {items.map((item) => (
          <div key={item.evidence_id}>
            <dt>{evidenceTitle(item)}</dt>
            <dd>{comparableValue(item)}</dd>
            <small className="mono">{item.source_ref}</small>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function ClaimResultView({ result, onReview }: { result: ClaimResult; onReview: () => void }) {
  const { decision, evidence_store: store, contract_analysis: analysis } = result;
  const byId = new Map(store.evidences.map((item) => [item.evidence_id, item]));
  const references = new Map(byId);
  const audit = byId.get("ev-form-description")?.attributes.narrative_audit as
    { status: string; quote?: string; finding?: string } | undefined;
  const auditLabels: Record<string, string> = {
    clear: "Aucun passage signalé par le modèle.", flagged: "Passage à vérifier par un gestionnaire.",
    unavailable: "Groq est indisponible. Les contrôles locaux ont été appliqués.",
    invalid_response: "La réponse du modèle a été écartée lors de la validation.",
    skipped: "Le récit doit contenir entre 1 et 8 000 caractères pour cet audit.",
    not_configured: "La clé Groq est absente sur le serveur.",
  };
  for (const item of store.evidences) {
    const id = clauseId(item);
    if (id) references.set(id, item);
  }
  const cited = decision.citations.flatMap((reference) => {
    const item = references.get(reference);
    return item ? [{ reference, item }] : [];
  });
  const [selectedId, setSelectedId] = useState(cited[0]?.item.evidence_id ?? store.evidences[0]?.evidence_id);
  const selected = selectedId ? byId.get(selectedId) : undefined;
  const origin = selected?.attributes.declaration_origin;
  const originalValue = selected?.attributes.pdf_extracted_value;
  const orderedEvidence = [...new Set([...cited.map(({ item }) => item), ...store.evidences])];
  const verdict = verdicts[decision.decision];
  const signals = decision.fraud_signals;
  const issueText = new Set(signals.map((signal) => signal.reason));
  const issues = [...new Set([...store.consistency.issues, ...decision.errors])].filter((issue) => !issueText.has(issue));
  const comparisonFor = (codes: string[]) => {
    const ids = new Set(signals.filter((signal) => codes.includes(signal.code)).flatMap((signal) => signal.evidence_ids));
    return store.evidences.filter((item) => ids.has(item.evidence_id));
  };
  const amounts = comparisonFor(["amount_mismatch", "estimate_totals_conflict"]);
  const dates = comparisonFor(["estimate_before_incident"]);

  function evidenceLink(reference: string, label = reference) {
    const target = references.get(reference);
    if (!target) return <span className="mono">{label}</span>;
    return <a href="#preuve-selectionnee" className="citation-link" onClick={() => setSelectedId(target.evidence_id)}>{label}</a>;
  }

  return (
    <div className="result-stack">
      <article className="panel decision-card" data-tone={verdict.tone}>
        <div className="decision-main">
          <div className="decision-heading">
            <div>
              <span className="mono">{decision.claim_id}</span>
              <h3>{verdict.label}</h3>
            </div>
            <span className="decision-route">{routes[decision.route]}</span>
          </div>
          <p>{decision.explanation}</p>
          {decision.route !== "automatic" && <div className="decision-next">
            <ul className="review-tasks">{reviewTasks(result).map((task) => <li key={task}>{task}</li>)}</ul>
            <a className="citation-link" href="#revue" onClick={onReview}>Ouvrir la file de revue</a>
          </div>}
        </div>
        <dl className="decision-facts">
          <div><dt>Cohérence des pièces</dt><dd>{consistencyLabels[store.consistency.status]}</dd></div>
          <div><dt>Score de risque</dt><dd>{Math.round(decision.fraud_score * 100)}<span> / 100</span></dd></div>
          {decision.eligible_amount_eur !== null &&
            <div><dt>Montant éligible</dt><dd>{currency.format(decision.eligible_amount_eur)}</dd></div>}
        </dl>
      </article>

      {(signals.length > 0 || issues.length > 0) && <article className="panel result-panel">
        <h3>Éléments à vérifier</h3>
        {amounts.length > 1 && <Comparison label="Montants à comparer" items={amounts} />}
        {dates.length > 1 && <Comparison label="Dates à comparer" items={dates} />}
        {signals.length > 0 && <ul className="signal-list">
          {signals.map((signal) => <li key={signal.code}>
            <p>{signal.reason}</p>
            <div className="citation-row">{signal.evidence_ids.map((id) => (
              <span key={id}>{evidenceLink(id, byId.has(id) ? evidenceTitle(byId.get(id)!) : id)}</span>
            ))}</div>
          </li>)}
        </ul>}
        {issues.length > 0 && <ul className="issue-list">{issues.map((issue) => <li key={issue}>{issue}</li>)}</ul>}
      </article>}

      <section className="panel result-panel" aria-labelledby="proofs-title">
        <h3 id="proofs-title">Preuves et clauses</h3>
        {cited.length > 0 && <ul className="citation-row" aria-label="Citations de la décision">
          {cited.map(({ reference, item }) => <li key={reference}>{evidenceLink(reference, evidenceTitle(item))}</li>)}
        </ul>}
        <div className="proof-layout">
          <ul className="proof-list" aria-label="Éléments du dossier">
            {orderedEvidence.map((item) => <li key={item.evidence_id}>
              <button type="button" aria-pressed={selectedId === item.evidence_id} onClick={() => setSelectedId(item.evidence_id)}>
                <span>{evidenceTitle(item)}</span>
                <small className="mono">{clauseId(item) ?? item.evidence_id}</small>
              </button>
            </li>)}
          </ul>
          <div id="preuve-selectionnee" tabIndex={-1} className="proof-detail" aria-live="polite">
            {selected ? <>
              <p className="eyebrow">{sourceLabels[selected.source_type]}</p>
              <h4>{evidenceTitle(selected)}</h4>
              <blockquote>{selected.claim}</blockquote>
              <dl>
                <div><dt>Source</dt><dd className="mono">{selected.source_ref}</dd></div>
                <div><dt>Identifiant de la preuve</dt><dd className="mono">{selected.evidence_id}</dd></div>
                {typeof origin === "string" && originLabels[origin] &&
                  <div><dt>Origine du champ</dt><dd>{originLabels[origin]}</dd></div>}
                {origin === "pdf_corrected" && (typeof originalValue === "string" || typeof originalValue === "number") &&
                  <div><dt>Valeur extraite avant correction</dt><dd>{typeof originalValue === "number" ? currency.format(originalValue) : originalValue}</dd></div>}
                {selected.source_type === "image" &&
                  <div><dt>Confiance de la détection</dt><dd>{Math.round(selected.confidence * 100)} %</dd></div>}
              </dl>
            </> : <p>Aucune preuve disponible.</p>}
          </div>
        </div>
      </section>

      {audit && <article className="panel result-panel"><h3>Audit du récit par Groq</h3>
        <p>{auditLabels[audit.status]}</p>{audit.quote && <>
          <p>{audit.finding === "prior_damage" ? "Dommage potentiellement antérieur" : "Type de sinistre à vérifier"}</p>
          <blockquote>{audit.quote}</blockquote>{evidenceLink("ev-form-description", "Voir le récit déclaré")}
        </>}</article>}
      {analysis && <article className="panel result-panel">
        <h3>Synthèse des clauses par Groq</h3>
        {analysis.status === "generated" ? <>
          <p>{analysis.summary}</p>
          <ul className="groq-citations">
            {analysis.citations.map((citation) => <li key={citation.clause_id}>
              {evidenceLink(citation.clause_id)}
              <blockquote>{citation.quote}</blockquote>
              <small className="mono">{citation.source_ref}</small>
            </li>)}
          </ul>
        </> : <p>{analysisMessages[analysis.status]}</p>}
      </article>}
    </div>
  );
}
