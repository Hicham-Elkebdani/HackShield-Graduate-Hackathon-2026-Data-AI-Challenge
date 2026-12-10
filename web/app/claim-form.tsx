"use client";

import { Icon } from "./action-icon";
import { useRef, useState, type FormEvent } from "react";

const maxFileBytes = 10_000_000;
const allowedAttachment = /\.(txt|pdf|jpe?g|png)$/i;
type DeclarationFields = {
  incident_date: string;
  incident_type: string;
  amount_eur: string;
  description: string;
};
type DeclarationPreview = { [Field in keyof DeclarationFields]: (Field extends "amount_eur" ? number : string) | null };
const coverageChoices = [
  ["collision_damage", "Dommages par collision"],
  ["third_party_liability", "Responsabilité civile"],
  ["theft", "Vol"],
  ["glass", "Bris de glace"],
] as const;

export function ClaimForm({
  apiUrl,
  submitting,
  busy,
  requestError,
  onSubmit,
}: {
  apiUrl: string;
  submitting: boolean;
  busy: boolean;
  requestError: string;
  onSubmit: (body: FormData) => Promise<void>;
}) {
  const [mode, setMode] = useState<"manual" | "pdf">("manual");
  const [declaration, setDeclaration] = useState<DeclarationFields>({
    incident_date: "", incident_type: "collision", amount_eur: "", description: "",
  });
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState("");
  const [importStatus, setImportStatus] = useState("");
  const [declarationPdf, setDeclarationPdf] = useState<File | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState("");
  const policyPanel = useRef<HTMLDetailsElement>(null);

  function updateDeclaration(field: keyof DeclarationFields, value: string) {
    setDeclaration((previous) => ({ ...previous, [field]: value }));
  }

  async function importDeclaration(input: HTMLInputElement) {
    const file = input.files?.[0];
    if (!file) return;
    input.value = "";
    setImportError("");
    setImportStatus("");
    setDeclarationPdf(null);
    if (!/\.pdf$/i.test(file.name) || file.size > maxFileBytes) {
      setImportError("Sélectionnez un PDF de 10 Mo maximum.");
      return;
    }

    setImporting(true);
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await fetch(`${apiUrl}/api/claims/declaration-preview`, { method: "POST", body });
      if (!response.ok) {
        const detail = (await response.json().catch(() => null))?.detail;
        setImportError((response.status === 422 || response.status === 413) && typeof detail === "string"
          ? detail : "Impossible de lire la déclaration. Réessayez ou saisissez les champs manuellement.");
        return;
      }
      const preview: DeclarationPreview = await response.json();
      setDeclaration({
        incident_date: preview.incident_date ?? "",
        incident_type: preview.incident_type ?? "",
        amount_eur: String(preview.amount_eur ?? ""),
        description: preview.description ?? "",
      });
      setDeclarationPdf(file);
      setImportStatus(Object.values(preview).some((value) => value === null)
        ? "Vérifiez les valeurs extraites et complétez les champs restés vides."
        : "Déclaration préremplie. Vérifiez les valeurs et corrigez-les si nécessaire avant l’analyse.");
    } catch {
      setImportError("Impossible de joindre l’API. Réessayez ou saisissez les champs manuellement.");
    } finally {
      setImporting(false);
    }
  }

  function selectFiles(input: HTMLInputElement) {
    const selected = Array.from(input.files ?? []);
    const invalid = selected.find((file) => !allowedAttachment.test(file.name) || file.size > maxFileBytes);
    if (invalid) {
      setError(`Pièce non ajoutée : « ${invalid.name} ». Formats TXT, PDF, JPG ou PNG, 10 Mo par fichier.`);
    } else {
      setError("");
      setFiles((previous) => {
        const entries = new Map([...previous, ...selected].map((file) => [
          JSON.stringify([file.name, file.size, file.lastModified]),
          file,
        ]));
        return Array.from(entries.values());
      });
    }
    input.value = "";
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || importing) return;
    setError("");
    const fields = new FormData(event.currentTarget);
    const text = (name: string) => String(fields.get(name) ?? "").trim();
    const narrative = text("incident-description");
    if (!narrative) {
      setError("Ajoutez une description de l’incident.");
      event.currentTarget.querySelector<HTMLInputElement>("#incident-description")?.focus();
      return;
    }

    const policyId = text("policy-reference");
    const startsOn = text("policy-start");
    const endsOn = text("policy-end");
    const deductible = text("policy-deductible");
    const deductibleAmount = Number(deductible);
    if (!policyId || !startsOn || !endsOn || endsOn < startsOn ||
        !deductible || !Number.isFinite(deductibleAmount) || deductibleAmount < 0) {
      if (policyPanel.current) policyPanel.current.open = true;
      setError("Vérifiez la référence, les dates de validité et la franchise de la police.");
      policyPanel.current?.scrollIntoView({ block: "nearest" });
      return;
    }

    const body = new FormData();
    body.append("claim_json", JSON.stringify({
      claim_id: `CLM-DEMO-${crypto.randomUUID().slice(0, 8).toUpperCase()}`,
      policy_id: policyId,
      incident: {
        date: text("incident-date"),
        type: text("incident-type"),
        description: narrative,
      },
      estimated_amount_eur: Number(text("declared-amount")),
    }));
    body.append("policy_json", JSON.stringify({
      policy_id: policyId,
      product: text("policy-product"),
      effective_from: startsOn,
      effective_to: endsOn,
      coverage: fields.getAll("policy-coverage"),
      deductible_eur: deductibleAmount,
    }));
    body.append("explain_contract", String(fields.has("explain-contract")));
    body.append("audit_story", String(fields.has("audit-story")));
    if (mode === "pdf" && declarationPdf) body.append("declaration_file", declarationPdf);
    for (const file of files) body.append("files", file);
    await onSubmit(body);
  }

  return (
    <form className="panel claim-form" onSubmit={submit} onInvalid={(event) => {
      if (policyPanel.current?.contains(event.target as Node)) policyPanel.current.open = true;
    }}>
      <fieldset disabled={busy || importing}>
        <legend>Déclaration du sinistre</legend>
        <fieldset className="declaration-options">
          <legend>Mode de saisie</legend>
          <label className="checkbox-label">
            <input type="radio" name="declaration-mode" checked={mode === "manual"} onChange={() => setMode("manual")} />
            <span>Saisir la déclaration</span>
          </label>
          <label className="checkbox-label">
            <input type="radio" name="declaration-mode" checked={mode === "pdf"} onChange={() => setMode("pdf")} />
            <span>Importer une déclaration PDF</span>
          </label>
        </fieldset>
        {mode === "pdf" && <div className="declaration-import">
          <label className="form-control">
            <span>Fichier de déclaration</span>
            <small id="declaration-hint">PDF texte ou scanné, 10 Mo et 20 pages maximum. Vérifiez les champs préremplis après la lecture.</small>
            <input className="field file-field" type="file" accept=".pdf,application/pdf"
              aria-describedby="declaration-hint" onChange={(event) => void importDeclaration(event.currentTarget)} />
          </label>
          <p className="declaration-status" role="status">{importing ? "Lecture de la déclaration…" : importStatus}</p>
          {importError && <div role="alert" className="notice notice-error">
            <p>{importError}</p>
            <p>Vous pouvez remplir les champs ci-dessous et lancer l’analyse.</p>
          </div>}
        </div>}
        <div className="form-grid">
          <label className="form-control">
            <span>Date de l’incident</span>
            <input className="field" type="date" name="incident-date" value={declaration.incident_date}
              onChange={(event) => updateDeclaration("incident_date", event.target.value)} required />
          </label>
          <label className="form-control">
            <span>Type de sinistre</span>
            <select className="field" name="incident-type" value={declaration.incident_type}
              onChange={(event) => updateDeclaration("incident_type", event.target.value)} required>
              <option value="" disabled>Sélectionner un type</option>
              <option value="collision">Collision</option>
              <option value="mechanical_failure">Panne mécanique</option>
              <option value="other">Autre incident</option>
            </select>
          </label>
          <label className="form-control">
            <span>Montant déclaré (€)</span>
            <input className="field" type="number" name="declared-amount" min="0" step="0.01" placeholder="1 850"
              value={declaration.amount_eur} onChange={(event) => updateDeclaration("amount_eur", event.target.value)} required />
          </label>
          <label className="form-control form-full">
            <span>Description de l’incident</span>
            <textarea className="field" id="incident-description" name="incident-description" rows={3}
              value={declaration.description} onChange={(event) => updateDeclaration("description", event.target.value)}
              placeholder="Exemple : choc latéral pendant une manœuvre de stationnement." required />
          </label>
        </div>

        <details className="policy-details" ref={policyPanel}>
          <summary>Police de démonstration · Modifier les garanties et la franchise</summary>
          <div className="form-grid">
            <label className="form-control">
              <span>Référence de la police</span>
              <input className="field" name="policy-reference" defaultValue="POL-DEMO" />
            </label>
            <label className="form-control">
              <span>Produit</span>
              <select className="field" name="policy-product" defaultValue="auto-premium">
                <option value="auto-premium">Auto Premium</option>
                <option value="auto-standard">Auto Standard</option>
                <option value="auto-basic">Auto Basic</option>
              </select>
            </label>
            <label className="form-control">
              <span>Début de validité</span>
              <input className="field" type="date" name="policy-start" defaultValue="2026-01-01" />
            </label>
            <label className="form-control">
              <span>Fin de validité</span>
              <input className="field" type="date" name="policy-end" defaultValue="2026-12-31" />
            </label>
            <label className="form-control">
              <span>Franchise (€)</span>
              <input className="field" type="number" name="policy-deductible" min="0" step="0.01" defaultValue={300} />
            </label>
            <fieldset className="form-full coverage-options">
              <legend>Garanties</legend>
              {coverageChoices.map(([code, name]) => (
                <label className="checkbox-label" key={code}>
                  <input type="checkbox" name="policy-coverage" value={code} defaultChecked={code === "collision_damage"} />
                  <span>{name}</span>
                </label>
              ))}
            </fieldset>
          </div>
        </details>

        <div className="attachment-box">
          <label className="form-control">
            <span>Pièces jointes</span>
            <small id="attachment-hint">Devis TXT ou PDF et photos JPG ou PNG. 10 Mo par fichier.</small>
            <input className="field file-field" type="file" multiple accept=".txt,.pdf,.png,.jpg,.jpeg"
              aria-describedby="attachment-hint" onChange={(event) => selectFiles(event.currentTarget)} />
          </label>
          {files.length > 0 && <ul aria-label="Pièces sélectionnées" className="attachment-list">
            {files.map((file) => (
              <li key={JSON.stringify([file.name, file.size, file.lastModified])}>
                <span>{file.name}</span>
                <button type="button" aria-label={`Retirer ${file.name}`} onClick={() => setFiles((current) => current.filter((item) => item !== file))}>
                  Retirer
                </button>
              </li>
            ))}
          </ul>}
        </div>

        <label className="checkbox-label groq-choice">
          <input type="checkbox" name="audit-story" />
          <span>Auditer le récit avec Groq <small>Envoie le récit et le type de sinistre à Groq pour repérer un passage à vérifier.</small></span>
        </label>
        <label className="checkbox-label groq-choice">
          <input type="checkbox" name="explain-contract" />
          <span>Demander une synthèse des clauses avec Groq <small>Les faits structurés utiles et les clauses citées sont envoyés à Groq.</small></span>
        </label>

        {(error || requestError) && <p role="alert" className="notice notice-error">{error || requestError}</p>}
        <button className="button form-submit" type="submit" aria-busy={submitting} disabled={busy || importing}>
          {submitting ? <span className="vc-spinner" aria-hidden="true" /> : <Icon name="arrow" />}
          {submitting ? "Analyse en cours…" : "Traiter le dossier"}
        </button>
      </fieldset>
    </form>
  );
}
