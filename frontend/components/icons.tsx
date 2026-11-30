// Thin-line icons (1.5px stroke), drawn to match the hairline rules of the layout.
const base = {
  width: 18,
  height: 18,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.5,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

export const Mic = ({ size = 18 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z" />
    <path d="M18 11a6 6 0 0 1-12 0M12 17v4" />
  </svg>
);
export const Stop = ({ size = 18 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <rect x="6" y="6" width="12" height="12" rx="1" />
  </svg>
);
export const Speaker = ({ size = 16 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M4 10v4h4l5 4V6l-5 4H4Z" />
    <path d="M16.5 9a4 4 0 0 1 0 6" />
  </svg>
);
export const Arrow = ({ size = 16 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M4 12h16M14 6l6 6-6 6" />
  </svg>
);
export const Check = ({ size = 16 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="m5 12.5 4.5 4.5L19 7.5" />
  </svg>
);
export const Close = ({ size = 16 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M6 6l12 12M18 6 6 18" />
  </svg>
);
