"use client";

import Link from "next/link";

export default function EvaluationError({ reset }: { reset: () => void }) {
  return <main className="ev-main"><h1>Rapport d’évaluation indisponible</h1>
    <p className="ev-note" role="alert">Le contenu du rapport n’a pas pu être affiché. Vérifiez le fichier dans le dossier results.</p>
    <div className="ev-source"><Link href="/">← Espace sinistres</Link><button onClick={reset}>Réessayer</button></div>
  </main>;
}
