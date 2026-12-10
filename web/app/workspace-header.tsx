"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "./action-icon";

const sections = [
  ["inspection", "Analyse"], ["resultat", "Justificatifs"], ["cas", "Cas de démo"],
  ["nouveau", "Nouveau dossier"], ["revue", "File de revue"],
] as const;

export function WorkspaceHeader() {
  const [active, setActive] = useState("inspection");
  const header = useRef<HTMLElement>(null);
  useEffect(() => {
    let frame = 0;
    const update = () => {
      const cutoff = (header.current?.offsetHeight ?? 0) + 65;
      let current: string = "inspection";
      for (const [id] of sections) {
        const section = document.getElementById(id);
        if (section && section.getBoundingClientRect().top <= cutoff) current = id;
      }
      if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2) current = "revue";
      setActive(current);
      frame = 0;
    };
    const schedule = () => { if (!frame) frame = requestAnimationFrame(update); };
    schedule();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, []);
  return <header className="vc-header" ref={header}>
    <a className="vc-skip" href="#inspection-title">Aller au dossier</a>
    <a href="#inspection" className="vc-brand"><span><Icon name="check" /></span>VeriClaim</a>
    <nav aria-label="Navigation principale">
      {sections.filter(([id]) => id !== "nouveau").map(([id, label]) =>
        <a href={"#" + id} key={id} aria-current={active === id ? "location" : undefined}>{label}</a>)}
      <a href="/evaluation" target="_blank" rel="noopener" aria-label="Évaluation (nouvel onglet)">Évaluation <Icon name="external" /></a>
    </nav>
    <a className="vc-new" href="#nouveau" aria-current={active === "nouveau" ? "location" : undefined}><Icon name="plus" />Nouveau dossier</a>
  </header>;
}
