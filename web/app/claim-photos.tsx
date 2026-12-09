"use client";

import { useEffect, useState } from "react";
import type { Evidence, PhotoAssessment } from "./claim-result";

const photoStatus = {
  detected: "Zones détectées",
  no_detection: "Aucune zone détectée. L’image peut tout de même montrer des dommages.",
  model_unavailable: "Analyse visuelle indisponible. Le modèle est absent.",
  error: "La photo n’a pas pu être analysée.",
};

function boxPosition({ attributes }: Evidence) {
  const { bbox_xyxy: box, image_width: width, image_height: height } = attributes;
  if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite) ||
      typeof width !== "number" || typeof height !== "number" || width <= 0 || height <= 0) return;
  const [x1, y1, x2, y2] = box;
  return { left: `${100 * x1 / width}%`, top: `${100 * y1 / height}%`,
    width: `${100 * (x2 - x1) / width}%`, height: `${100 * (y2 - y1) / height}%` };
}

function ClaimPhoto({ file, assessment, evidence }: {
  file: File;
  assessment: PhotoAssessment;
  evidence: Evidence[];
}) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    const photoUrl = URL.createObjectURL(file);
    setUrl(photoUrl);
    return () => URL.revokeObjectURL(photoUrl);
  }, [file]);

  return <figure className="claim-photo">
    <figcaption><strong>{file.name}</strong><p>{photoStatus[assessment.status]}</p></figcaption>
    {url && <div className="claim-photo-image">
      <img src={url} alt="Photo du véhicule déposée pour ce dossier" />
      {evidence.map((item, index) => {
        const position = boxPosition(item);
        return position && <div className="damage-box" style={position} key={item.evidence_id} aria-hidden="true">
          <span>{index + 1}</span>
        </div>;
      })}
    </div>}
    {evidence.length > 0 && <ol className="damage-scores" aria-label="Scores de détection">
      {evidence.map((item, index) => <li key={item.evidence_id}>Zone {index + 1} <strong>{Math.round(item.confidence * 100)} %</strong></li>)}
    </ol>}
  </figure>;
}

export function ClaimPhotos({ attachments, assessments, evidence }: {
  attachments: File[];
  assessments: PhotoAssessment[];
  evidence: Map<string, Evidence>;
}) {
  const available = assessments.filter((photo) => attachments[photo.attachment_index]);
  if (!available.length) return null;
  return <section className="panel result-panel" aria-labelledby="claim-photos-title">
    <h3 id="claim-photos-title">Photos du véhicule</h3>
    <div className="claim-photos">
      {available.map((photo) => <ClaimPhoto key={photo.attachment_index} file={attachments[photo.attachment_index]}
        assessment={photo} evidence={photo.evidence_ids.flatMap((id) => evidence.get(id) ?? [])} />)}
    </div>
  </section>;
}
