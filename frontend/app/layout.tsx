import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Mukta, Tiro_Devanagari_Marathi } from "next/font/google";
import "./globals.css";
import { Shell } from "@/components/Nav";
import { AuthProvider } from "@/lib/auth";

// Tiro Devanagari Marathi: a Marathi book face with a matching Latin, for headings.
// Mukta (Ek Type, Mumbai): Devanagari and Latin drawn together, for reading.
const tiro = Tiro_Devanagari_Marathi({ variable: "--font-tiro", subsets: ["devanagari", "latin"], weight: "400", style: ["normal", "italic"] });
const mukta = Mukta({ variable: "--font-mukta", subsets: ["devanagari", "latin"], weight: ["400", "500", "600", "700"] });
const plexMono = IBM_Plex_Mono({ variable: "--font-plex-mono", subsets: ["latin"], weight: ["400", "500", "600"] });

const DESCRIPTION =
  "File a complaint in Marathi, Hindi or English, by voice, text or a plain phone call. LokSetu routes it, tracks it and escalates before deadlines are missed. A person always decides sensitive cases.";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "https://loksetu-lime.vercel.app"),
  title: { default: "LokSetu · लोकसेतू: every complaint deserves an answer", template: "%s · LokSetu" },
  description: DESCRIPTION,
  applicationName: "LokSetu",
  openGraph: { title: "LokSetu · लोकसेतू", description: DESCRIPTION, siteName: "LokSetu", locale: "en_IN", type: "website" },
  twitter: { card: "summary_large_image", title: "LokSetu · लोकसेतू", description: DESCRIPTION },
};

export const viewport: Viewport = { themeColor: "#26348a" };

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
