import type { Metadata } from "next";
import { Hanken_Grotesk, IBM_Plex_Mono, Instrument_Serif, Noto_Sans_Devanagari, Tiro_Devanagari_Marathi } from "next/font/google";
import "./globals.css";
import { Nav } from "@/components/Nav";
import { AuthProvider } from "@/lib/auth";

const hanken = Hanken_Grotesk({ variable: "--font-hanken", subsets: ["latin"] });
const instrument = Instrument_Serif({ variable: "--font-instrument", subsets: ["latin"], weight: "400", style: ["normal", "italic"] });
const plexMono = IBM_Plex_Mono({ variable: "--font-plex-mono", subsets: ["latin"], weight: ["400", "500"] });
const devanagari = Noto_Sans_Devanagari({ variable: "--font-deva", subsets: ["devanagari", "latin"] });
const devaDisplay = Tiro_Devanagari_Marathi({ variable: "--font-deva-display", subsets: ["devanagari", "latin"], weight: "400" });

export const metadata: Metadata = {
  title: "LokSetu: agentic grievance redressal",
  description:
    "File a complaint in Marathi, Hindi or English, by voice or text. LokSetu routes it, tracks it and escalates before deadlines are missed. A person always decides sensitive cases.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${hanken.variable} ${instrument.variable} ${plexMono.variable} ${devanagari.variable} ${devaDisplay.variable} h-full`}
    >
      <body className="flex min-h-full flex-col">
        <AuthProvider>
          <Nav />
          <main className="flex-1">{children}</main>
        </AuthProvider>
        <footer className="mx-auto w-full max-w-[1400px] px-6 pb-8 pt-16 sm:px-10">
          <div className="flex flex-wrap items-baseline justify-between gap-4 border-t border-line pt-5 text-[12px] text-muted">
            <p>A hackathon prototype. All data is synthetic. AI output is a suggestion, never a verified fact.</p>
            <p className="display text-[15px] italic">लोकसेतू · the bridge between people and administration</p>
          </div>
        </footer>
      </body>
    </html>
  );
}
