import { ImageResponse } from "next/og";
import { BrandMarkSvg } from "./BrandMark";

export const alt = "LokSetu: every complaint deserves an answer. Nanded district grievance desk.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const HEADLINE = "Every complaint deserves an answer.";

/** The brand's Tiro face, only the letters the card uses. Falls back to the default if offline. */
async function tiro(): Promise<ArrayBuffer | null> {
  try {
    const text = encodeURIComponent(`LokSetu${HEADLINE}`);
    const css = await (await fetch(`https://fonts.googleapis.com/css2?family=Tiro+Devanagari+Marathi&text=${text}`)).text();
    const url = css.match(/src: url\((.+?)\) format/)?.[1];
    return url ? await (await fetch(url)).arrayBuffer() : null;
  } catch {
    return null;
  }
}

/** The card shown when a LokSetu link is shared on WhatsApp, X, LinkedIn and the like. */
export default async function OpengraphImage() {
  const font = await tiro();
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", background: "#f4eee2", padding: "72px 84px", fontFamily: font ? "Tiro" : "serif" }}>
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", flex: 1 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 28 }}>
            <BrandMarkSvg size={128} />
            <div style={{ display: "flex", fontSize: 84, letterSpacing: -1 }}>
              <span style={{ color: "#1f1b16" }}>Lok</span>
              <span style={{ color: "#26348a" }}>Setu</span>
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ fontSize: 64, color: "#1f1b16", lineHeight: 1.1, maxWidth: 900 }}>{HEADLINE}</div>
            <div style={{ marginTop: 26, fontSize: 30, color: "#6b6255", fontFamily: "sans-serif" }}>
              Nanded district grievance desk · speak, type or call in Marathi, Hindi or English
            </div>
          </div>
        </div>
        <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 18, display: "flex" }}>
          <div style={{ flex: 3, background: "#26348a" }} />
          <div style={{ flex: 1, background: "#e0a21b" }} />
        </div>
      </div>
    ),
    { ...size, fonts: font ? [{ name: "Tiro", data: font, weight: 400, style: "normal" }] : undefined },
  );
}
