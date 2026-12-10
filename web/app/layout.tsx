import type { Metadata } from "next";
import "./globals.css";
import "./inspection.css";
import "./workspace.css";

export const metadata: Metadata = {
  title: "VeriClaim | HackShield E2",
  description: "Inspection des dommages automobiles, comparaison des pièces et suivi des décisions de couverture.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="fr"><body>{children}</body></html>;
}
