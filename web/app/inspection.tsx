"use client";

import { useEffect, useRef, useState } from "react";
import { comparableValue, consistencyLabels, evidenceTitle, routes, verdicts, type ClaimResult, type Evidence } from "./claim-result";
import { PhotoFrame, viewName, type InspectionPhoto } from "./inspection-photo";

import { Icon } from "./action-icon";

const currency = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", minimumFractionDigits: 0, maximumFractionDigits: 2 });
const money = (value: unknown) => typeof value === "number" ? currency.format(value) : "—";
const photoStatus = {
  detected: "Dommage détecté",
  no_detection: "Aucune zone détectée sur cette photo.",
  model_unavailable: "Modèle de détection indisponible.",
  low_quality: "Qualité insuffisante pour analyser cette photo.",
  error: "Cette photo n’a pas pu être analysée.",
};
const sheetNames = { form: "Déclaration", quote: "Devis du garage", compare: "Comparer les pièces" };
type Sheet = keyof typeof sheetNames;

function EvidenceRows({ title, items }: { title: string; items: Evidence[] }) {
  return <section className="inspection-evidence"><h3>{title}</h3>
    {items.length ? <dl>{items.map(item => <div key={item.evidence_id}>
      <dt>{evidenceTitle(item)}</dt><dd>{comparableValue(item)}</dd><small>{item.source_ref}</small>
    </div>)}</dl> : <p>Aucune donnée extraite pour cette pièce.</p>}
  </section>;
}

export function Inspection({ result, attachments, demo, onReview }: {
  result: ClaimResult; attachments: File[]; demo: boolean; onReview: () => void;
}) {
  const { decision, evidence_store: store, photo_assessments: assessments } = result;
  const evidence = store.evidences;
  const [files, setFiles] = useState<{ index: number; src: string; name: string }[]>([]);
  const [photoIndex, setPhotoIndex] = useState(0);
  const [view, setView] = useState(0);
  const [zoneIndex, setZoneIndex] = useState(0);
  const [sheet, setSheet] = useState<Sheet>("compare");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const images = attachments.flatMap((file, index) => /\.(jpg|jpeg|png)$/i.test(file.name)
      ? [{ index, src: URL.createObjectURL(file), name: file.name }] : []);
    setFiles(images);
    setPhotoIndex(0); setView(0); setZoneIndex(0);
    return () => images.forEach(file => URL.revokeObjectURL(file.src));
  }, [attachments]);
  const sources = demo ? [{ index: 1, src: "/inspection/portiere.jpg", name: "Portière arrière" }] : files;
  const photos: InspectionPhoto[] = sources.map(file => {
    const assessment = assessments?.find(item => item.attachment_index === file.index);
    return { ...file, assessment, zones: evidence.filter(item => assessment?.evidence_ids.includes(item.evidence_id)) };
  });
  const photo = photos[photoIndex];
  const zone = photo?.zones[zoneIndex];
  const percent = zone ? Math.round(zone.confidence * 100) : null;
  const options = photos.flatMap((item, index) =>
    (photos.length === 1 && item.zones.length ? [0, 1, 2] : [0]).map(level => ({
      index, level, label: photos.length === 1 ? viewName(level) : item.name,
    })));
  const form = evidence.filter(item => item.evidence_id.startsWith("ev-form-"));
  const quote = evidence.filter(item => item.source_type === "pdf");
  const declared = form.find(item => item.evidence_id === "ev-form-amount")?.attributes.amount_eur;
  const deductible = evidence.find(item => item.evidence_id === "ev-policy-deductible")?.attributes.deductible_eur;
  const amounts = [...new Set(quote.filter(item => item.evidence_id.startsWith("ev-doc-amount-")).map(item => item.attributes.amount_eur))];
  const isReview = decision.route !== "automatic";
  function openSheet(next: Sheet) {
    setSheet(next);
    dialog.current?.showModal();
  }
  function selectPhoto(index: number, level: number) {
    if (index !== photoIndex) setZoneIndex(0);
    setPhotoIndex(index); setView(level);
  }
  return <section className="inspection" id="inspection" aria-labelledby="inspection-title">
    <header className="inspection-bar">
      <div className="inspection-case">{decision.claim_id}{demo && <small>Démo</small>}</div>
      <h1 id="inspection-title" tabIndex={-1}>Résultat de l’analyse</h1>
      <dl className="inspection-metrics">
        <div><dt>Montant déclaré</dt><dd>{money(declared)}</dd></div>
        <div><dt>Devis de réparation</dt><dd>{amounts.length > 1 ? amounts.length + " totaux" : money(amounts[0])}</dd></div>
        <div><dt>Franchise</dt><dd>{money(deductible)}</dd></div>
      </dl>
    </header>

    <div className="inspection-desk" data-photo={Boolean(photo)}>
      <section className="inspection-card inspection-outcome" aria-labelledby="outcome-title" data-tone={verdicts[decision.decision].tone}>
        <div className="outcome-heading"><h2 id="outcome-title">{verdicts[decision.decision].label}</h2>
          <span>{routes[decision.route]}</span></div>
        <p className="outcome-reason">{decision.explanation}</p>
        {isReview && decision.fraud_signals.length > 0 &&
          <p className="outcome-signal">{decision.fraud_signals[0].reason}</p>}
        <dl className="outcome-facts">
          <div><dt>Risque de fraude</dt><dd>{Math.round(decision.fraud_score * 100)} <small>/ 100</small></dd></div>
          <div><dt>Cohérence des pièces</dt><dd>{consistencyLabels[store.consistency.status]}</dd></div>
          {decision.eligible_amount_eur !== null && <div><dt>Montant éligible</dt><dd>{money(decision.eligible_amount_eur)}</dd></div>}
        </dl>
        <a href="#resultat" className="outcome-link">Voir les justificatifs <Icon name="arrow" /></a>
      </section>
      <div className="inspection-gallery">
        <div className="inspection-viewer">
          {photo ? <PhotoFrame photo={photo} view={view} zone={zoneIndex} fill={demo} /> :
            <div className="inspection-documents"><p className="inspection-muted">Aucune photo jointe</p>
              <EvidenceRows title={quote.length ? "Devis de réparation" : "Déclaration du sinistre"} items={quote.length ? quote : form} /></div>}
        </div>
        {options.length > 0 && <div className="inspection-strip" role="group" aria-label="Vues du véhicule">
          {options.map(({ index, level, label }) => <button type="button" key={index + "-" + level} title={label}
            aria-label={label} aria-pressed={index === photoIndex && view === level} onClick={() => selectPhoto(index, level)}>
            <PhotoFrame photo={photos[index]} view={level} zone={index === photoIndex ? zoneIndex : 0} thumbnail />
            <span>{label}</span>
          </button>)}
        </div>}
      </div>
      <aside className="inspection-sidebar" aria-label="Analyse des pièces">
        {photo && <section className="inspection-card"><h2>Détail de la photo</h2>
          <div className="inspection-file"><Icon name="photo" /><div><strong>Photo {String(photoIndex + 1).padStart(2, "0")}</strong><p>{photo.name}</p></div></div>
            {photo.zones.length > 1 && <label className="inspection-zones">Zone de dommage
              <select value={zoneIndex} onChange={event => setZoneIndex(Number(event.target.value))}>
                {photo.zones.map((item, index) => <option key={item.evidence_id} value={index}>Zone {index + 1} · {Math.round(item.confidence * 100)} %</option>)}
              </select></label>}
            <div className="inspection-score"><h3>Score de détection</h3>
              {percent !== null ? <div><progress aria-label="Confiance de la zone sélectionnée" max={100} value={percent} /><b>{percent} %</b></div> :
                <p>{photo.assessment ? photoStatus[photo.assessment.status] : "Analyse visuelle indisponible."}</p>}
            </div>
        </section>}
        <section className="inspection-card inspection-sources"><h2>Pièces associées</h2>
          {(["form", "quote"] as const).map(item => <button className="inspection-row" key={item} onClick={() => openSheet(item)}>
            <Icon name="file" />{sheetNames[item]}<Icon name="next" /></button>)}
          <button className="inspection-compare" onClick={() => openSheet("compare")}><Icon name="swap" />Comparer les pièces</button>
          {isReview && <a className="outcome-link" href="#revue" onClick={onReview}><Icon name="eye" />Ouvrir la file de revue</a>}
        </section>
      </aside>
    </div>
    <dialog className="inspection-dialog" aria-labelledby="inspection-dialog-title" ref={dialog}>
      <header><h2 id="inspection-dialog-title">{sheetNames[sheet]}</h2><button onClick={() => dialog.current?.close()} aria-label="Fermer"><Icon name="close" /></button></header>
      {sheet === "compare" && photo && <figure className="inspection-exhibit">
        <div><PhotoFrame photo={photo} view={0} zone={zoneIndex} /></div>
        <figcaption><strong>{photo.name}</strong>
          <p>{percent !== null ? "Zone " + (zoneIndex + 1) + " · " + percent + " %" :
            photo.assessment ? photoStatus[photo.assessment.status] : "Analyse visuelle indisponible."}</p>
          {zone && <small>{zone.evidence_id}</small>}
        </figcaption>
      </figure>}
      <div className="inspection-columns">
        {sheet !== "quote" && <EvidenceRows title="Déclaration du sinistre" items={form} />}
        {sheet !== "form" && <EvidenceRows title="Devis de réparation" items={quote} />}
      </div>
      {sheet === "compare" && store.consistency.issues.length > 0 && <section className="inspection-issues"><h3>Points à vérifier</h3>
        <ul>{store.consistency.issues.map(issue => <li key={issue}>{issue}</li>)}</ul></section>}
    </dialog>
  </section>;
}
