"use client";

import { useEffect, useRef, useState } from "react";
import { DemoCases, type DemoCase } from "./demo-cases";
import { ClaimForm } from "./claim-form";
import { ClaimResultView, type ClaimResult } from "./claim-result";
import { ClaimReview, reviewTasks, savedReviews, saveReviews, type ReviewOutcome, type ReviewTicket } from "./claim-review";

const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export default function Home() {
  const [cases, setCases] = useState<DemoCase[]>([]);
  const [loadingCases, setLoadingCases] = useState(true);
  const [loadingCase, setLoadingCase] = useState<string | null>(null);
  const [result, setResult] = useState<ClaimResult | null>(null);
  const [attachments, setAttachments] = useState<File[]>([]);
  const [reviews, setReviews] = useState<ReviewTicket[]>([]);
  const [storageError, setStorageError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [listError, setListError] = useState("");
  const resultHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const refresh = () => {
      const saved = savedReviews();
      if (saved) setReviews(saved);
      else setStorageError(true);
    };
    refresh();
    window.addEventListener("storage", refresh);
    return () => window.removeEventListener("storage", refresh);
  }, []);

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

  function updateReviews(tickets: ReviewTicket[]) {
    setReviews(tickets);
    setStorageError(!saveReviews(tickets));
  }

  function showResult(analyzed: ClaimResult) {
    const { claim_id: claimId, route } = analyzed.decision;
    if (route !== "automatic") {
      const tickets = savedReviews() ?? reviews;
      const prior = tickets.find((ticket) => ticket.claimId === claimId);
      const ticket = { ...prior, claimId, route, tasks: reviewTasks(analyzed) };
      updateReviews([ticket, ...tickets.filter((item) => item.claimId !== claimId)]);
    }
    setResult(analyzed);
  }

  function recordReview(claimId: string, outcome: ReviewOutcome, note: string) {
    updateReviews((savedReviews() ?? reviews).map((ticket) =>
      ticket.claimId === claimId ? { ...ticket, outcome, note } : ticket));
  }

  async function loadCase(claimId: string) {
    setBusy(true); setLoadingCase(claimId); setError(""); setResult(null);
    setAttachments([]);
    try {
      const response = await fetch(`${API}/api/cases/${encodeURIComponent(claimId)}`);
      if (!response.ok) throw new Error(await response.text());
      showResult(await response.json());
    } catch {
      setError("Impossible d’analyser le dossier. Vérifiez la connexion avec l’API, puis réessayez.");
    } finally { setBusy(false); setLoadingCase(null); }
  }

  async function submit(data: FormData) {
    setBusy(true); setError(""); setUploadError(""); setResult(null);
    setAttachments([]);
    try {
      const response = await fetch(`${API}/api/claims/upload`, { method: "POST", body: data });
      if (!response.ok) {
        setUploadError(response.status === 413
          ? "Une pièce dépasse la limite de 10 Mo par fichier."
          : response.status === 422
            ? "Le dossier a été rejeté. Vérifiez les champs et les formats des pièces."
            : "Le serveur n’a pas pu traiter le dossier. Réessayez.");
        return;
      }
      const analyzed: ClaimResult = await response.json();
      setAttachments(data.getAll("files").filter((file): file is File => file instanceof File));
      showResult(analyzed);
    } catch {
      setUploadError("Impossible de joindre l’API. Vérifiez que VeriClaim est lancé.");
    } finally { setBusy(false); }
  }

  return <>
    <header className="app-header">
      <div className="app-header-inner">
        <a href="#haut" className="wordmark"><span aria-hidden="true">V</span>VeriClaim</a>
        <nav aria-label="Navigation principale">
          <a href="#cas">Cas de démonstration</a>
          <a href="#nouveau">Nouveau dossier</a>
          <a href="#resultat">Résultat</a>
          <a href="#revue">File de revue</a>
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
      <ClaimForm apiUrl={API} busy={busy} submitting={busy && loadingCase === null} requestError={uploadError} onSubmit={submit} />
    </section>

    <section id="resultat" className="workspace-section" aria-labelledby="result-title">
      <div className="section-heading">
        <h2 id="result-title" tabIndex={-1} ref={resultHeading}>Résultat</h2>
        {result && <a className="button button-secondary" href="#cas">Analyser un autre cas <span aria-hidden="true">↑</span></a>}
      </div>
      {busy && <p role="status" className="panel">Analyse du dossier en cours…</p>}
      {!busy && !result && <p className="panel">Analysez un dossier pour afficher son résultat.</p>}
      {result && <ClaimResultView key={result.decision.claim_id} result={result} attachments={attachments} />}
    </section>
    <ClaimReview tickets={reviews} storageError={storageError} onSave={recordReview} />
    <footer className="workspace-footer">VeriClaim · Prototype HackShield E2</footer>
  </main></>;
}
