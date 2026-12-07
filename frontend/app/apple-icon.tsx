import { ImageResponse } from "next/og";
import { BrandMarkSvg } from "./BrandMark";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

/** Home-screen icon: the mark on paper, since iOS adds its own rounded corners. */
export default function AppleIcon() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", background: "#f4eee2" }}>
        <BrandMarkSvg size={136} />
      </div>
    ),
    size,
  );
}
