"use client";

import { useEffect, useRef, useState } from "react";
import { DemoCases, type DemoCase } from "./demo-cases";

type Evidence = { evidence_id: string; source_type: string; source_ref: string; claim: string; confidence: number };
type Signal = { code: string; reason: string; weight: number; evidence_ids: string[] };
type ContractAnalysis = {
  status: "not_configured" | "generated" | "unavailable" | "invalid_response";
  summary: string | null;
  citations: { clause_id: string; quote: string; source_ref: string }[];
};
type Result = {
  decision: { claim_id: string; decision: string; route: string; fraud_score: number; fraud_signals: Signal[];
    eligible_amount_eur: number | null; citations: string[]; confidence: number; explanation: string; errors: string[] };
  evidence_store: { evidences: Evidence[]; consistency: { status: string; issues: string[] } };
  contract_analysis?: ContractAnalysis | null;
};
const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const contractMessages = {
  not_configured: "La synthèse Groq n’est pas configurée sur le serveur.",
  unavailable: "La synthèse est momentanément indisponible.",
  invalid_response: "La synthèse a été écartée lors de la vérification.",
};

export default function Home() {
  const [cases, setCases] = useState<DemoCase[]>([]);
  const [loadingCases, setLoadingCases] = useState(true);
  const [loadingCase, setLoadingCase] = useState<string | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [listError, setListError] = useState("");
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const [claimText, setClaimText] = useState("{\n  \"claim_id\": \"CLM-DEMO\",\n  \"policy_id\": \"POL-DEMO\",\n  \"incident\": {\"date\": \"2026-11-17\", \"type\": \"collision\", \"description\": \"Choc latéral\"},\n  \"estimated_amount_eur\": 1850\n}");
  const [policyText, setPolicyText] = useState("{\n  \"policy_id\": \"POL-DEMO\",\n  \"product\": \"auto-premium\",\n  \"effective_from\": \"2026-01-01\",\n  \"effective_to\": \"2026-12-31\",\n  \"coverage\": [\"collision_damage\"],\n  \"deductible_eur\": 300\n}");
  const [files, setFiles] = useState<File[]>([]);
  const [explainContract, setExplainContract] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API}/api/cases`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Cases unavailable");
        return response.json();
      })
      .then(setCases)
      .catch(() => {
        if (!controller.signal.aborted) setListError("L’API est indisponible. Vérifiez que VeriClaim est lancé.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingCases(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (result && resultHeading.current) {
      resultHeading.current.focus({ preventScroll: true });
      resultHeading.current.scrollIntoView({ block: "start" });
    }
  }, [result]);

  async function loadCase(claimId: string) {
    setBusy(true); setLoadingCase(claimId); setError(""); setResult(null);
    try {
      const response = await fetch(`${API}/api/cases/${encodeURIComponent(claimId)}`);
      if (!response.ok) throw new Error(await response.text());
      setResult(await response.json());
    } catch {
      setError("Impossible d’analyser le dossier. Vérifiez la connexion avec l’API, puis réessayez.");
    } finally { setBusy(false); setLoadingCase(null); }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setResult(null);
    try {
      const data = new FormData();
      data.append("claim_json", JSON.stringify(JSON.parse(claimText)));
      data.append("policy_json", JSON.stringify(JSON.parse(policyText)));
      data.append("explain_contract", String(explainContract));
      files.forEach(file => data.append("files", file));
      const response = await fetch(`${API}/api/claims/upload`, { method: "POST", body: data });
      if (!response.ok) throw new Error(await response.text());
      setResult(await response.json());
    } catch (e) { setError(String(e)); } finally { setBusy(false); }
  }

  const decision = result?.decision;
  const contractAnalysis = result?.contract_analysis;
  const verdict = decision?.decision === "covered" ? "Couvert" : decision?.decision === "not_covered" ? "Non couvert" : "À examiner";
  return <>
    <header className="app-header">
      <div className="app-header-inner">
        <a href="#haut" className="wordmark"><span aria-hidden="true">V</span>VeriClaim</a>
        <nav aria-label="Navigation principale">
          <a href="#cas">Cas de démonstration</a>
          <a href="#nouveau">Nouveau dossier</a>
          <a href="#resultat">Résultat</a>
        </nav>
      </div>
    </header>

    <main id="haut" className="workspace">
      <div className="workspace-intro">
        <p className="eyebrow">HackShield E2</p>
        <h1>Analyse des sinistres automobiles</h1>
        <p>Examinez une décision et retrouvez les pièces et clauses qui la justifient.</p>
      </div>

    {listError && <p role="alert" className="notice notice-error">{listError}</p>}
    {error && <p role="alert" className="notice notice-error">{error}</p>}
    <DemoCases cases={cases} loading={loadingCases} loadingCase={loadingCase} busy={busy} onAnalyze={loadCase} />

    <section id="nouveau" className="workspace-section" aria-labelledby="new-case-title">
      <div className="section-heading"><div><h2 id="new-case-title">Nouveau dossier</h2><p>Ajoutez une déclaration, une police et les pièces disponibles.</p></div></div>
      <form className="panel" onSubmit={submit}>
        <label className="label">Déclaration JSON</label><textarea className="field mb-3 mt-1 h-36 font-mono text-xs" value={claimText} onChange={e => setClaimText(e.target.value)} />
        <label className="label">Police JSON</label><textarea className="field mb-3 mt-1 h-36 font-mono text-xs" value={policyText} onChange={e => setPolicyText(e.target.value)} />
        <label className="label">Pièces</label><input className="field mb-4 mt-1" type="file" multiple accept=".txt,.pdf,.png,.jpg,.jpeg" onChange={e => setFiles(Array.from(e.target.files || []))} />
        <label className="mb-4 flex items-start gap-2 text-sm text-slate-700">
          <input className="mt-1" type="checkbox" checked={explainContract} onChange={e => setExplainContract(e.target.checked)} />
          <span>Demander une synthèse des clauses avec Groq. Seuls les faits structurés utiles et les clauses citées sont envoyés.</span>
        </label>
        <button className="button" disabled={busy} type="submit">Traiter le dossier</button>
      </form>
    </section>

    <section id="resultat" className="workspace-section" aria-labelledby="result-title">
      <div className="section-heading"><h2 id="result-title" tabIndex={-1} ref={resultHeading}>Résultat</h2></div>
      {busy && <p role="status" className="panel">Analyse du dossier en cours…</p>}
      {!busy && !decision && <p className="panel">Analysez un dossier pour afficher son résultat.</p>}
      {decision && <div className="space-y-6">
      <div className="panel grid gap-5 md:grid-cols-4"><div><p className="label">Dossier</p><p className="mt-2 font-bold">{decision.claim_id}</p></div><div><p className="label">Décision</p><p className="mt-2 text-2xl font-bold">{verdict}</p></div><div><p className="label">Route</p><p className="mt-2 font-bold">{decision.route}</p></div><div><p className="label">Risque de fraude</p><p className="mt-2 text-2xl font-bold">{Math.round(decision.fraud_score * 100)}/100</p></div></div>
      <div className="grid gap-6 lg:grid-cols-2"><div className="panel"><h2 className="text-xl font-bold">Justification</h2><p className="mt-3">{decision.explanation}</p>{decision.eligible_amount_eur !== null && <p className="mt-4 text-xl font-bold text-emerald-700">Montant éligible : {decision.eligible_amount_eur.toFixed(2)} €</p>}<p className="label mt-5">Citations</p><div className="mt-2 flex flex-wrap gap-2">{decision.citations.map(c => <span className="rounded bg-sky-50 px-2 py-1 font-mono text-xs text-sky-900" key={c}>{c}</span>)}</div></div>
        <div className="panel"><h2 className="text-xl font-bold">Contrôles</h2><p className="mt-3 text-sm">Cohérence : <strong>{result!.evidence_store.consistency.status}</strong></p>{result!.evidence_store.consistency.issues.map((issue, i) => <p className="mt-2 text-sm text-amber-800" key={i}>• {issue}</p>)}{decision.errors.map((issue, i) => <p className="mt-2 text-sm text-red-800" key={i}>• {issue}</p>)}{decision.fraud_signals.map(s => <div className="mt-3 rounded-lg bg-amber-50 p-3 text-sm" key={s.code}><strong>{s.code} (+{s.weight.toFixed(2)})</strong><p>{s.reason}</p><p className="font-mono text-xs">{s.evidence_ids.join(", ")}</p></div>)}</div></div>
      {contractAnalysis && <div className="panel">
        <h2 className="text-xl font-bold">Synthèse des clauses par Groq</h2>
        {contractAnalysis.status === "generated" ? <>
          <p className="mt-3">{contractAnalysis.summary}</p>
          <ul className="mt-4 space-y-3">
            {contractAnalysis.citations.map(citation => <li className="border-l-2 border-sky-200 pl-3" key={citation.clause_id}>
              <blockquote className="text-sm">{citation.quote}</blockquote>
              <p className="mt-1 font-mono text-xs text-slate-500">{citation.source_ref}</p>
            </li>)}
          </ul>
        </> : <p className="mt-3 text-sm text-slate-600">
          {contractMessages[contractAnalysis.status]}
        </p>}
      </div>}
      <div className="panel"><h2 className="text-xl font-bold">EvidenceStore</h2><div className="mt-4 grid gap-3 md:grid-cols-2">{result!.evidence_store.evidences.map(ev => <article className="rounded-xl border border-slate-200 p-4" key={ev.evidence_id}><p className="font-mono text-xs font-bold text-sky-800">{ev.evidence_id}</p><p className="mt-2 text-sm">{ev.claim}</p><p className="mt-2 text-xs text-slate-500">{ev.source_type} · {ev.source_ref} · confiance {ev.confidence.toFixed(2)}</p></article>)}</div></div>
      </div>}
    </section>
    <footer className="workspace-footer">VeriClaim · Prototype HackShield E2</footer>
  </main></>;
}
