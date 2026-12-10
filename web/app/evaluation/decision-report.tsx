import { useState } from "react";
import { decisions, number, percent, routes, type CaseRow, type FraudMode, type Report } from "./report";

type DecisionData = Exclude<Report, { kind: "vision" }>;
const perturbations: Record<string, string> = {
  missing_document: "Retrait du devis", missing_file: "Fichier introuvable",
  amount_mismatch: "Montant contradictoire", out_of_policy_date: "Incident hors période de couverture",
};
const filterLabels = { all: "Tous les dossiers", mismatch: "Écart de décision ou de routage", fp: "Faux positifs", fn: "Faux négatifs" };
type CaseFilter = keyof typeof filterLabels;

export function Metric({ title, value, detail }: { title: string; value: string; detail: string }) {
  return <div className="ev-metric"><dt>{title}</dt><dd>{value}</dd><small>{detail}</small></div>;
}

function CaseTable({ cases, mode, holdout }: { cases: CaseRow[]; mode: FraudMode; holdout: boolean }) {
  const [filter, setFilter] = useState<CaseFilter>("all");
  const [search, setSearch] = useState("");
  const visible = cases.filter(row => {
    const query = search.trim().toLocaleLowerCase("fr");
    const matches = (row.claim_id + " " + (row.scenario ?? "")).toLocaleLowerCase("fr").includes(query);
    if (!matches || filter === "all") return matches;
    if (filter === "mismatch") return !row.decision_correct || !row.route_correct;
    return row[mode] === filter;
  });
  return <section className="ev-panel ev-cases"><div className="ev-panel-head">
    <h2>Résultats par dossier</h2><span aria-live="polite">{visible.length} / {cases.length} dossiers</span></div>
    <div className="ev-filters"><label>Rechercher<input type="search" placeholder="Identifiant ou scénario" value={search}
      onChange={e => setSearch(e.target.value)} /></label>
      <label><span id="case-filter-label">Afficher</span><select aria-labelledby="case-filter-label" value={filter} onChange={e => setFilter(e.target.value as CaseFilter)}>
        {Object.entries(filterLabels).filter(([key]) => holdout || (key !== "fp" && key !== "fn")).map(([key, title]) =>
          <option key={key} value={key}>{title}</option>)}</select></label></div>
    {holdout && (filter === "fp" || filter === "fn") && <p className="ev-note">Classement selon {mode === "fraud_at_0_60" ? "le seuil de risque de 0,60" : "le routage en revue fraude"}.</p>}
    {visible.length ? <div className="ev-scroll" role="region" tabIndex={0} aria-label="Comparaison des résultats par dossier">
      <table><thead><tr><th>Dossier</th><th>Référence attendue</th><th>Résultat obtenu</th><th>Risque / 100</th></tr></thead>
        <tbody>{visible.map(row => <tr key={row.claim_id}><th scope="row"><code>{row.claim_id}</code>
          {row.scenario && <small>{row.scenario}</small>}</th>
          <td>{decisions[row.expected_decision]}<small>{routes[row.expected_route]}</small></td>
          <td><span className={row.decision_correct ? "" : "ev-warn"}>{decisions[row.actual_decision]}{!row.decision_correct && " · écart"}</span>
            <small className={row.route_correct ? "" : "ev-warn"}>{routes[row.actual_route]}{!row.route_correct && " · écart"}</small></td>
          <td>{number(row.fraud_score * 100)}</td></tr>)}</tbody></table></div> :
      <p className="ev-empty">Aucun dossier ne correspond à ces critères.</p>}
  </section>;
}

export function DecisionReport({ report }: { report: DecisionData }) {
  const [mode, setMode] = useState<FraudMode>("fraud_at_0_60");
  const { cases, metrics, sample_size: size } = report.data;
  const counts = Object.keys(routes).map(key => ({ key, count: cases.filter(row => row.actual_route === key).length }));
  const matrix = report.kind === "holdout" ? report.data.metrics[mode] : {
    ...report.data.metrics.fraud_confusion, precision: report.data.metrics.fraud_high_risk_precision,
    recall: report.data.metrics.fraud_high_risk_recall, f1: report.data.metrics.fraud_high_risk_f1,
  };
  return <>
    <div className="ev-section-title"><h2>{report.kind === "holdout" ? "Dossiers de test indépendants" : "Dossiers de développement"}</h2>
      <p>{size} dossiers synthétiques · {report.kind === "holdout" ? "Attendus fixés avant l’évaluation, jeu distinct des cas fournis." : "Cas fournis par les organisateurs."}</p></div>
    <dl className="ev-kpis">
      <Metric title="Décisions correctes" value={percent(metrics.decision_accuracy)} detail={cases.filter(row => row.decision_correct).length + " sur " + size + " dossiers"} />
      <Metric title="Routages corrects" value={percent(metrics.route_accuracy)} detail={cases.filter(row => row.route_correct).length + " sur " + size + " dossiers"} />
      <Metric title="Dossiers en revue" value={percent(metrics.human_review_rate)} detail="Revue humaine ou revue fraude" />
      <Metric title="Latence moyenne" value={number(metrics.latency_ms_mean) + " ms"} detail={"95ᵉ percentile · " + number(metrics.latency_ms_p95) + " ms"} />
    </dl>
    <div className="ev-columns"><section className="ev-panel"><h2>Orientation des dossiers</h2>
      <div className="ev-routebars">{counts.map(({ key, count }) => <div key={key} data-route={key}>
        <div><span>{routes[key]}</span><b>{count} <small>· {percent(size ? count / size : null)}</small></b></div>
        <progress value={count} max={size || 1} aria-label={routes[key]} /></div>)}</div>
      <dl className="ev-facts">
        <div><dt>Dossiers avec citation invalide</dt><dd>{report.kind === "holdout" ? report.data.metrics.claims_with_invalid_citations : percent(report.data.metrics.invalid_citation_rate)}</dd></div>
        <div><dt>Dossiers avec toutes les clauses attendues</dt><dd>{percent(report.kind === "holdout" ? report.data.metrics.required_clauses_recall : report.data.metrics.required_clause_recall)}</dd></div>
        {report.kind === "holdout" && <div><dt>Champs de devis exacts ({report.data.metrics.estimate_fields_measured} mesurés)</dt><dd>{percent(report.data.metrics.estimate_field_exact_match)}</dd></div>}
      </dl></section>
      <section className="ev-panel"><h2>Détection du risque de fraude</h2>
        {report.kind === "holdout" ? <label className="ev-mode"><span id="fraud-mode-label">Critère évalué</span><select aria-labelledby="fraud-mode-label" value={mode} onChange={e => setMode(e.target.value as FraudMode)}>
          <option value="fraud_at_0_60">Score de risque ≥ 0,60</option><option value="fraud_review_route">Routage en revue fraude</option>
        </select></label> : <p className="ev-note">Seuil du score de risque ≥ 0,60</p>}
        <table className="ev-matrix"><caption className="sr-only">Matrice de confusion selon le risque attendu</caption>
          <thead><tr><th scope="col">Attendu / obtenu</th><th scope="col">Signalé</th><th scope="col">Non signalé</th></tr></thead>
          <tbody><tr><th scope="row">Risque élevé</th><td><b>{matrix.tp}</b><small>Vrais positifs</small></td><td className="ev-warn"><b>{matrix.fn}</b><small>Faux négatifs</small></td></tr>
            <tr><th scope="row">Risque faible</th><td className="ev-warn"><b>{matrix.fp}</b><small>Faux positifs</small></td><td><b>{matrix.tn}</b><small>Vrais négatifs</small></td></tr></tbody></table>
        <dl className="ev-triplet"><div><dt>Précision</dt><dd>{percent(matrix.precision)}</dd></div><div><dt>Rappel</dt><dd>{percent(matrix.recall)}</dd></div><div><dt>F1</dt><dd>{percent(matrix.f1)}</dd></div></dl>
      </section></div>
    <CaseTable cases={cases} holdout={report.kind === "holdout"} mode={mode} />
    {report.kind === "development" && <section className="ev-panel"><h2>Tests de perturbation</h2>
      <ul className="ev-checks">{report.data.perturbations.map(item => <li key={item.name}>
        <div><strong>{perturbations[item.name] ?? item.name}</strong><small>Attendu · {routes[item.expected_route]} / Obtenu · {routes[item.route]}</small></div>
        <b className={item.passed ? "" : "ev-warn"}>{item.passed ? "Réussi" : "Échec"}</b></li>)}</ul></section>}
    <p className="ev-note">Latence du moteur local, de la validation au résultat. Navigateur, réseau, Groq et vision sont hors du périmètre mesuré. Coût API estimé du parcours mesuré : {number(metrics.api_cost_eur_per_claim)} € par dossier.</p>
  </>;
}
