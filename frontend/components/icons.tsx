// Rounded line icons (1.8px stroke) used inside tinted tiles and the sidebar.
const base = {
  width: 18,
  height: 18,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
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
export const Phone = ({ size = 18 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2Z" />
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

export const Home = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="m3 11 9-7 9 7" /><path d="M5 10v9a1 1 0 0 0 1 1h4v-6h4v6h4a1 1 0 0 0 1-1v-9" />
  </svg>
);

export const Search = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <circle cx="11" cy="11" r="6.5" /><path d="m20 20-4-4" />
  </svg>
);

export const Info = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" />
  </svg>
);

export const Help = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h.01" />
  </svg>
);

export const Shield = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6l-7-3Z" /><path d="m9 12 2 2 4-4" />
  </svg>
);

export const Bolt = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M13 3 5 14h6l-1 7 8-11h-6l1-7Z" />
  </svg>
);

export const Users = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <circle cx="9" cy="8" r="3" /><path d="M3.5 19a5.5 5.5 0 0 1 11 0" /><circle cx="17" cy="9" r="2.3" /><path d="M16 14.2a4.6 4.6 0 0 1 5 4.3" />
  </svg>
);

export const Chart = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />
  </svg>
);

export const Bell = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15L6 16Z" /><path d="M10 21h4" />
  </svg>
);

export const Globe = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.7 2.6 4 5.6 4 9s-1.3 6.4-4 9c-2.7-2.6-4-5.6-4-9s1.3-6.4 4-9Z" />
  </svg>
);

export const Grid = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <rect x="4" y="4" width="7" height="7" rx="1.5" /><rect x="13" y="4" width="7" height="7" rx="1.5" /><rect x="4" y="13" width="7" height="7" rx="1.5" /><rect x="13" y="13" width="7" height="7" rx="1.5" />
  </svg>
);

export const List = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01" />
  </svg>
);

export const Alert = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M12 3 2.5 20h19L12 3Z" /><path d="M12 10v4.5M12 17.5h.01" />
  </svg>
);

export const Logout = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M9 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h3M15 8l4 4-4 4M19 12H9" />
  </svg>
);

export const Sparkle = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M12 3.5 13.9 9l5.6 1.9-5.6 1.9L12 18.3 10.1 12.8 4.5 10.9 10.1 9 12 3.5ZM18.5 16l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8.8-2Z" />
  </svg>
);

export const Doc = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M7 3h7l4 4v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" /><path d="M14 3v4h4M9 12h6M9 16h6" />
  </svg>
);

export const Clock = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" />
  </svg>
);

export const Map = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="m9 4-6 2v14l6-2 6 2 6-2V4l-6 2-6-2ZM9 4v14M15 6v14" />
  </svg>
);

export const Eye = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" /><circle cx="12" cy="12" r="2.8" />
  </svg>
);

export const Layers = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 13 9 5 9-5" />
  </svg>
);

export const Camera = ({ size = 20 }: { size?: number }) => (
  <svg {...base} width={size} height={size}>
    <path d="M4 8h3l1.5-2h7L17 8h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z" /><circle cx="12" cy="13" r="3.5" />
  </svg>
);

/**
 * The LokSetu mark. A setu (bridge) over the Godavari, which runs through Nanded, held inside a
 * speech bubble: a citizen's voice carried across to the administration. Haldi arch, paper deck,
 * river in a light indigo. `onDark` adds a fine rim so the badge holds its edge on navy.
 */
export const Logo = ({ size = 40, onDark = false, title }: { size?: number; onDark?: boolean; title?: string }) => (
  <svg width={size} height={size} viewBox="0 0 64 64" fill="none" role={title ? "img" : undefined} aria-hidden={title ? undefined : true}>
    {title && <title>{title}</title>}
    <path d={MARK.badge} fill="#26348a" stroke={onDark ? "#fffcf5" : "none"} strokeOpacity="0.3" strokeWidth="1.5" />
    <path d={MARK.arch} stroke="#e0a21b" strokeWidth="4.6" strokeLinecap="round" />
    <path d={MARK.deck} stroke="#fffcf5" strokeWidth="4.2" strokeLinecap="round" />
    <path d={MARK.hangers} stroke="#fffcf5" strokeWidth="2.8" strokeLinecap="round" />
    <path d={MARK.river} stroke="#9fb0ea" strokeWidth="2.6" strokeLinecap="round" />
  </svg>
);

/** The mark's paths, shared with the favicon, the app icon and the link-preview card. */
export const MARK = {
  badge: "M14 2h36a12 12 0 0 1 12 12v32a12 12 0 0 1-12 12H24l-12 6v-6.6A12 12 0 0 1 2 46V14A12 12 0 0 1 14 2z",
  arch: "M10.5 40.5C16 23 24 15.5 32 15.5S48 23 53.5 40.5",
  deck: "M8 40.5h48",
  hangers: "M21 40.5V26.5M32 40.5V20M43 40.5V26.5",
  river: "M15 49c3.4-2 6.8-2 10.2 0s6.8 2 10.2 0 6.8-2 10.2 0 5 1.4 6.4.6",
};
