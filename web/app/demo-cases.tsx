export type DemoCase = { claim_id: string; incident_type: string };

const caseDetails: Record<string, { title: string; description: string }> = {
  "CLM-SYN-001": {
    title: "Collision en stationnement",
    description: "Un choc latéral avec déclaration, police et devis.",
  },
  "CLM-SYN-002": {
    title: "Devis manquant",
    description: "Un impact avant avec un dossier incomplet.",
  },
  "CLM-SYN-003": {
    title: "Déclaration et devis incohérents",
    description: "Le montant déclaré et la date du devis soulèvent des écarts.",
  },
  "CLM-SYN-004": {
    title: "Panne mécanique",
    description: "Une défaillance du moteur sans collision déclarée.",
  },
};

export function incidentLabel(type: string) {
  if (type === "collision") return "Collision";
  if (type === "mechanical_failure") return "Panne mécanique";
  return "Autre incident";
}

type Props = {
  cases: DemoCase[];
  loading: boolean;
  loadingCase: string | null;
  busy: boolean;
  onAnalyze: (claimId: string) => void;
};

export function DemoCases({ cases, loading, loadingCase, busy, onAnalyze }: Props) {
  return (
    <section id="cas" aria-labelledby="demo-title" className="workspace-section">
      <div className="section-heading">
        <div>
          <h2 id="demo-title">Cas de démonstration</h2>
          <p>Choisissez un dossier synthétique pour suivre son analyse.</p>
        </div>
        <a className="button button-secondary" href="#nouveau">Nouveau dossier <span aria-hidden="true">↗</span></a>
      </div>
      {loading && <p role="status" className="panel">Chargement des cas de démonstration…</p>}
      {!loading && !cases.length && <p className="panel">Aucun cas de démonstration disponible.</p>}
      <div className="case-grid" aria-busy={loading}>
        {cases.map((item) => {
          const details = caseDetails[item.claim_id];
          return (
            <article className="case-card" key={item.claim_id}>
              <div className="case-meta">
                <span className="case-type">{incidentLabel(item.incident_type)}</span>
                <span className="mono">{item.claim_id}</span>
              </div>
              <h3>{details?.title ?? incidentLabel(item.incident_type)}</h3>
              {details && <p>{details.description}</p>}
              <button
                className="case-action" aria-busy={loadingCase === item.claim_id}
                type="button"
                disabled={busy}
                aria-label={loadingCase === item.claim_id ? `Analyse en cours pour ${item.claim_id}` : `Analyser le dossier ${item.claim_id}`}
                onClick={() => onAnalyze(item.claim_id)}
              >
                {loadingCase === item.claim_id ? "Analyse en cours…" : "Analyser le dossier"}
                {loadingCase === item.claim_id ? <span className="vc-spinner" aria-hidden="true" /> : <span aria-hidden="true">→</span>}
              </button>
            </article>
          );
        })}
      </div>
    </section>
  );
}
