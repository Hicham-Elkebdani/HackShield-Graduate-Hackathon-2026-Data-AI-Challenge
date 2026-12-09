"use client";

import { useEffect, useState } from "react";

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
type Case = { claim_id: string; incident_type: string };
const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const contractMessages = {
  not_configured: "La synthèse Groq n’est pas configurée sur le serveur.",
  unavailable: "La synthèse est momentanément indisponible.",
  invalid_response: "La synthèse a été écartée lors de la vérification.",
};

export default function Home() {
  const [cases, setCases] = useState<Case[]>([]);
  const [selected, setSelected] = useState("CLM-SYN-001");
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [claimText, setClaimText] = useState("{\n  \"claim_id\": \"CLM-DEMO\",\n  \"policy_id\": \"POL-DEMO\",\n  \"incident\": {\"date\": \"2026-11-17\", \"type\": \"collision\", \"description\": \"Choc latéral\"},\n  \"estimated_amount_eur\": 1850\n}");
  const [policyText, setPolicyText] = useState("{\n  \"policy_id\": \"POL-DEMO\",\n  \"product\": \"auto-premium\",\n  \"effective_from\": \"2026-01-01\",\n  \"effective_to\": \"2026-12-31\",\n  \"coverage\": [\"collision_damage\"],\n  \"deductible_eur\": 300\n}");
  const [files, setFiles] = useState<File[]>([]);
  const [explainContract, setExplainContract] = useState(false);

  useEffect(() => { fetch(`${API}/api/cases`).then(r => r.json()).then(setCases).catch(() => setError("API indisponible. Lancez le serveur FastAPI.")); }, []);

  async function loadCase() {
    setBusy(true); setError("");
    try {
      const response = await fetch(`${API}/api/cases/${selected}`);
      if (!response.ok) throw new Error(await response.text());
      setResult(await response.json());
    } catch (e) { setError(String(e)); } finally { setBusy(false); }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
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
  return <main className="mx-auto max-w-7xl p-5 md:p-10">
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div><p className="label text-sky-700">HackShield E2 · Prototype automobile</p><h1 className="mt-2 text-4xl font-bold">VeriClaim</h1><p className="mt-2 text-slate-600">Une décision lisible, fondée sur des preuves vérifiables.</p></div>
      <div className="rounded-full bg-sky-100 px-4 py-2 text-sm font-semibold text-sky-900">Données de démonstration synthétiques</div>
    </header>

    <section className="grid gap-6 lg:grid-cols-2">
      <div className="panel"><h2 className="text-xl font-bold">Cas fournis</h2><p className="mb-5 mt-1 text-sm text-slate-600">Parcourir les quatre situations utilisées pour vérifier le système.</p>
        <div className="flex gap-3"><select className="field" value={selected} onChange={e => setSelected(e.target.value)}>{cases.map(c => <option key={c.claim_id} value={c.claim_id}>{c.claim_id} · {c.incident_type}</option>)}</select><button className="button" onClick={loadCase} disabled={busy}>Analyser</button></div>
      </div>
      <form className="panel" onSubmit={submit}><h2 className="text-xl font-bold">Votre dossier</h2><p className="mb-4 mt-1 text-sm text-slate-600">Fournir la déclaration, la police et un devis TXT/PDF. Les photos sont facultatives.</p>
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

    {error && <p role="alert" className="mt-6 rounded-lg border border-red-200 bg-red-50 p-4 text-red-800">{error}</p>}
    {decision && <section className="mt-6 space-y-6">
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
    </section>}
    <footer className="mt-10 text-xs text-slate-500">Prototype de recherche. Le score est un signal de revue, pas une preuve de fraude.</footer>
  </main>;
}
