"use client";

import { useEffect, useRef, useState } from "react";
import { comparableValue, evidenceTitle, verdicts, type ClaimResult, type Evidence } from "./claim-result";
import { PhotoFrame, viewName, type InspectionPhoto } from "./inspection-photo";

const paths = {
  check: "m3 12 6 6L21 5",
  photo: "M3 4h18v16H3z M3 16l5-6 4 4 3-3 6 6",
  file: "M5 2h9l5 5v15H5z M14 2v6h5",
  eye: "M2 12s3.7-7 10-7 10 7 10 7-3.7 7-10 7S2 12 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  next: "m9 4 8 8-8 8",
  down: "m5 9 7 7 7-7",
  swap: "M3 8h17m-5-5 5 5-5 5 M21 16H4m5-5-5 5 5 5",
  close: "m5 5 14 14 M19 5 5 19",
};
function Icon({ name }: { name: keyof typeof paths }) {
  return <svg className="inspection-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth={name === "check" ? 3.6 : 1.65} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name]} />
  </svg>;
}

const currency = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", minimumFractionDigits: 0, maximumFractionDigits: 2 });
const money = (value: unknown) => typeof value === "number" ? currency.format(value) : "—";
const photoStatus = {
  detected: "Dommage détecté",
  no_detection: "Aucune zone détectée sur cette photo.",
  model_unavailable: "Modèle de détection indisponible.",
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
  const menu = useRef<HTMLDetailsElement>(null);
  const viewer = useRef<HTMLDivElement>(null);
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
      <details ref={menu} className="inspection-menu">
        <summary aria-label="VeriClaim, navigation"><Icon name="check" /><b>VeriClaim</b><Icon name="down" /></summary>
        <nav aria-label="Navigation principale" onClick={() => { if (menu.current) menu.current.open = false; }}>
          <a href="#nouveau">Nouveau dossier</a><a href="#cas">Cas de démonstration</a>
          <a href="#resultat">Décision et preuves</a><a href="#revue">File de revue</a>
          <a href="/evaluation" target="_blank" rel="noopener" aria-label="Évaluation (nouvel onglet)">Évaluation ↗</a>
        </nav>
      </details>
      <div className="inspection-case">{decision.claim_id}{demo && <small>Démo</small>}</div>
      <h1 id="inspection-title" tabIndex={-1}>Inspection des dommages</h1>
      <span className="inspection-status" data-tone={verdicts[decision.decision].tone}>{verdicts[decision.decision].label}</span>
      <dl className="inspection-metrics">
        <div><dt>Montant déclaré</dt><dd>{money(declared)}</dd></div>
        <div><dt>Devis de réparation</dt><dd>{amounts.length > 1 ? amounts.length + " totaux" : money(amounts[0])}</dd></div>
        <div><dt>Franchise</dt><dd>{money(deductible)}</dd></div>
      </dl>
    </header>

    <div className="inspection-desk">
      <div className="inspection-gallery">
        <div className="inspection-viewer" ref={viewer} tabIndex={-1}>
          {photo ? <PhotoFrame photo={photo} view={view} zone={zoneIndex} fill={demo} /> :
            <div className="inspection-empty"><Icon name="photo" /><h2>Aucune photo jointe</h2><a href="#resultat">Consulter la décision et les preuves</a></div>}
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
        <section className="inspection-card"><h2>Détail de la preuve</h2>
          {photo ? <><div className="inspection-file"><Icon name="photo" /><div><strong>Photo {String(photoIndex + 1).padStart(2, "0")}</strong><p>{photo.name}</p></div></div>
            {photo.zones.length > 1 && <label className="inspection-zones">Zone de dommage
              <select value={zoneIndex} onChange={event => setZoneIndex(Number(event.target.value))}>
                {photo.zones.map((item, index) => <option key={item.evidence_id} value={index}>Zone {index + 1} · {Math.round(item.confidence * 100)} %</option>)}
              </select></label>}
            <div className="inspection-score"><h3>Score de détection</h3>
              {percent !== null ? <div><progress aria-label="Confiance de la zone sélectionnée" max={100} value={percent} /><b>{percent} %</b></div> :
                <p>{photo.assessment ? photoStatus[photo.assessment.status] : "Analyse visuelle indisponible."}</p>}
            </div></> : <p className="inspection-muted">Aucune preuve photographique disponible pour ce dossier.</p>}
        </section>
        <section className="inspection-card inspection-sources"><h2>Pièces associées</h2>
          {(["form", "quote"] as const).map(item => <button className="inspection-row" key={item} onClick={() => openSheet(item)}>
            <Icon name="file" />{sheetNames[item]}<Icon name="next" /></button>)}
          <div className="inspection-flow">
            <div className="inspection-nodes">
              <button disabled={!photo} onClick={() => { setView(0); viewer.current?.focus(); }}><Icon name="photo" />Photo</button>
              <button onClick={() => openSheet("quote")}><Icon name="file" />Devis</button>
            </div>
            <svg className="inspection-connections" viewBox="0 0 200 42" preserveAspectRatio="none" aria-hidden="true"><path d="M50 0v12q0 5 5 5h38q7 0 7 7v12 M150 0v12q0 5-5 5h-38q-7 0-7 7"/><path d="m96 32 4 5 4-5"/></svg>
            <a href={isReview ? "#revue" : "#resultat"} onClick={isReview ? onReview : undefined}><Icon name="eye" />{isReview ? "Revue" : "Décision"}</a>
          </div>
          <button className="inspection-compare" onClick={() => openSheet("compare")}><Icon name="swap" />Comparer les pièces</button>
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
