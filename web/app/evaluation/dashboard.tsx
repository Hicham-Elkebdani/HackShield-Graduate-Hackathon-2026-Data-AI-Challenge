"use client";

import { useEffect, useState } from "react";
import { DecisionReport, Metric } from "./decision-report";
import { datasets, percent, type Dataset, type PhotoDetection, type Report, type Vision } from "./report";

const api = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const reports = { holdout: "evaluation-holdout.json", development: "evaluation.json", vision: "vision.json" };

function detectionSummary(photo: PhotoDetection) {
  if (photo.status === "detected") return photo.confidence == null
    ? "Dommage détecté" : `Détection à ${percent(photo.confidence)}`;
  if (photo.status === "no_detection") return "Aucune zone détectée";
  return photo.status;
}

function VisionReport({ data }: { data: Vision }) {
  const metrics = data.test_metrics;
  return <><div className="ev-section-title"><h2>Détection des dommages sur VehiDE</h2>
    <p>Jeu de {data.split} · Classe {data.class_names.join(", ")}
      {data.exported_history_last_epoch ? ` · ${data.exported_history_last_epoch} époques` : ""}</p></div>
    <dl className="ev-kpis">
      <Metric title="mAP à 0,50" value={percent(metrics.map50)} detail="Recouvrement minimal de 50 %" />
      <Metric title="mAP de 0,50 à 0,95" value={percent(metrics.map50_95)} detail="Moyenne sur plusieurs seuils" />
      <Metric title="Précision" value={percent(metrics.precision)} detail="Qualité des détections émises" />
      <Metric title="Rappel" value={percent(metrics.recall)} detail="Part des dommages retrouvés" />
    </dl>
    <section className="ev-panel"><h2>{data.examples.claim_id ? `Comparaison sur ${data.examples.claim_id}` : "Exemples de démonstration"}</h2>
      <p className="ev-note">Photos synthétiques inspectées manuellement. Seuil de confiance appliqué aux exemples : {percent(data.examples.confidence_threshold)}.</p>
      <ul className="ev-checks">{data.examples.photos.map(photo => <li key={photo.file}>
        <div><strong>{photo.label ?? photo.file.split("/").pop()}</strong>
          <small>{photo.previous ? "Poids précédent · " + detectionSummary(photo.previous) : ""}</small>
          <small>{photo.previous ? "Poids actuel · " : ""}{detectionSummary(photo)}</small>
        </div></li>)}</ul></section></>;
}

type LoadState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; report: Report };
function ReportView({ dataset }: { dataset: Dataset }) {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [revision, setRevision] = useState(0);
  const url = api + "/api/evaluations/" + dataset;
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(url, { signal: controller.signal, cache: "no-store" });
        if (!response.ok) throw new Error(response.status === 404 ? "Le rapport est absent du dossier results." : "Le serveur n’a pas pu lire le rapport.");
        const data = await response.json();
        if (dataset === "vision" ? !data?.test_metrics || !Array.isArray(data?.examples?.photos) :
          !Array.isArray(data?.cases) || !data?.metrics || data.sample_size !== data.cases.length) throw new Error("Le format du rapport est invalide.");
        if (!controller.signal.aborted) setState({ status: "ready", report: { kind: dataset, data } });
      } catch (error) {
        if (!controller.signal.aborted) setState({ status: "error", message: error instanceof TypeError ?
          "Impossible de joindre l’API VeriClaim." : error instanceof Error ? error.message : "Rapport indisponible." });
      }
    }
    void load();
    return () => controller.abort();
  }, [dataset, revision, url]);

  function refresh() {
    setState({ status: "loading" });
    setRevision(value => value + 1);
  }
  if (state.status === "loading") return <p className="ev-panel" role="status">Chargement du rapport…</p>;
  if (state.status === "error") return <section className="ev-panel"><p role="alert">{state.message}</p>
    <button className="ev-action" onClick={refresh}>Réessayer</button></section>;
  const { report } = state;
  return <>{report.kind === "vision" ? <VisionReport data={report.data} /> : <DecisionReport report={report} />}
    <footer className="ev-source"><a href={url} target="_blank" rel="noopener">Source · {reports[dataset]} ↗</a>
      <button onClick={refresh}>Actualiser les mesures</button></footer></>;
}

export default function Dashboard() {
  const [dataset, setDataset] = useState<Dataset>("holdout");
  return <><div className="ev-datasets" role="group" aria-label="Jeu d’évaluation">
    {(Object.keys(datasets) as Dataset[]).map(key => <button key={key} aria-pressed={key === dataset}
      onClick={() => setDataset(key)}>{datasets[key]}</button>)}</div>
    <ReportView key={dataset} dataset={dataset} /></>;
}
