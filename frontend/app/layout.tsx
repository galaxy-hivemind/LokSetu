import type { Metadata } from "next";
import { IBM_Plex_Mono, Mukta, Tiro_Devanagari_Marathi } from "next/font/google";
import "./globals.css";
import { Shell } from "@/components/Nav";
import { AuthProvider } from "@/lib/auth";

// Tiro Devanagari Marathi: a Marathi book face with a matching Latin, for headings.
// Mukta (Ek Type, Mumbai): Devanagari and Latin drawn together, for reading.
const tiro = Tiro_Devanagari_Marathi({ variable: "--font-tiro", subsets: ["devanagari", "latin"], weight: "400", style: ["normal", "italic"] });
const mukta = Mukta({ variable: "--font-mukta", subsets: ["devanagari", "latin"], weight: ["400", "500", "600", "700"] });
const plexMono = IBM_Plex_Mono({ variable: "--font-plex-mono", subsets: ["latin"], weight: ["400", "500", "600"] });

export const metadata: Metadata = {
  title: "LokSetu: agentic grievance redressal",
  description:
    "File a complaint in Marathi, Hindi or English, by voice or text. LokSetu routes it, tracks it and escalates before deadlines are missed. A person always decides sensitive cases.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${tiro.variable} ${mukta.variable} ${plexMono.variable} h-full`}
    >
      <body className="min-h-full">
        <AuthProvider>
          <Shell>{children}</Shell>
        </AuthProvider>
      </body>
    </html>
  );
}
