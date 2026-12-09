import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VeriClaim | HackShield E2",
  description: "Prototype de décision traçable pour sinistres automobiles",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="fr"><body>{children}</body></html>;
}
