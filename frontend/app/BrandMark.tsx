import { MARK } from "@/components/icons";

/** The mark as plain SVG for generated images (app icon, link preview). */
export function BrandMarkSvg({ size, background }: { size: number; background?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" style={background ? { background } : undefined}>
      <path d={MARK.badge} fill="#26348a" />
      <path d={MARK.arch} stroke="#e0a21b" strokeWidth="4.6" strokeLinecap="round" />
      <path d={MARK.deck} stroke="#fffcf5" strokeWidth="4.2" strokeLinecap="round" />
      <path d={MARK.hangers} stroke="#fffcf5" strokeWidth="2.8" strokeLinecap="round" />
      <path d={MARK.river} stroke="#9fb0ea" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}
