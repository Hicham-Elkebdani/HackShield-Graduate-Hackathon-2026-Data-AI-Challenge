import type { Metadata } from "next";
import Link from "next/link";
import Dashboard from "./dashboard";
import "./evaluation.css";

export const metadata: Metadata = { title: "Évaluation du système | VeriClaim" };

export default function EvaluationPage() {
  return <div className="ev-shell">
    <header className="ev-bar"><div><Link href="/" className="ev-brand"><span aria-hidden="true">✓</span> VeriClaim</Link>
      <Link href="/">← Espace sinistres</Link></div></header>
    <main className="ev-main"><h1>Tableau de bord d’évaluation</h1>
      <Dashboard />
    </main></div>;
}
