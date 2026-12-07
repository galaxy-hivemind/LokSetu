"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { Grid, Help, Home, Info, List, Logo, Logout, Search, Shield } from "@/components/icons";

type Item = { href: string; label: string; icon: React.ReactNode; match?: (p: string) => boolean };

type Area = "home" | "citizen" | "officer" | "supervisor";

function areaOf(path: string): Area {
  if (path === "/officer" || path.startsWith("/officer/")) return "officer";
  if (path === "/supervisor" || path.startsWith("/supervisor/")) return "supervisor";
  if (path.startsWith("/citizen") || path.startsWith("/track")) return "citizen";
  return "home";
}

const PORTAL_LABEL: Record<Area, string> = {
  home: "Nanded district grievance desk",
  citizen: "Citizen portal",
  officer: "Officer portal",
  supervisor: "Supervisor portal",
};
const SIGN_OUT_TO: Record<Area, string> = {
  home: "/",
  citizen: "/citizen",
  officer: "/officer/login",
  supervisor: "/supervisor/login",
};

/**
 * The app shell. Each portal looks and navigates on its own: citizens get the light sidebar,
 * officers and supervisors the dark navy one with only their own pages. Staff sign-in pages
 * have no sidebar at all. On small screens the sidebar collapses to a top bar.
 */
export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { user, citizen, ready, logout } = useAuth();
  const area = areaOf(path);
  const staffArea = area === "officer" || area === "supervisor";
  const signedIn = staffArea ? !!user : !!citizen;
  const name = staffArea ? user?.display_name : citizen?.name;
  const roleLine = staffArea ? user?.role : "citizen";

  const homeItems: Item[] = [
    { href: "/", label: "Home", icon: <Home />, match: (p) => p === "/" },
    { href: "/citizen", label: "Citizen portal", icon: <List />, match: () => false },
    { href: "/officer/login", label: "Officer portal", icon: <Grid />, match: () => false },
    { href: "/supervisor/login", label: "Supervisor portal", icon: <Shield />, match: () => false },
  ];
  const itemsByArea: Record<Area, Item[]> = {
    home: homeItems,
    citizen: [
      { href: "/citizen", label: "File a complaint", icon: <List />, match: (p) => p.startsWith("/citizen") },
      { href: "/track", label: "Track complaint", icon: <Search />, match: (p) => p.startsWith("/track") },
      { href: "/", label: "All portals", icon: <Help />, match: () => false },
    ],
    officer: [
      { href: "/officer", label: "Complaints queue", icon: <List />, match: (p) => p === "/officer" },
      { href: "/", label: "LokSetu home", icon: <Home />, match: () => false },
    ],
    supervisor: [
      { href: "/supervisor", label: "District dashboard", icon: <Grid />, match: (p) => p === "/supervisor" },
      { href: "/supervisor/cases", label: "All cases", icon: <List />, match: (p) => p.startsWith("/supervisor/cases") },
      { href: "/", label: "LokSetu home", icon: <Home />, match: () => false },
    ],
  };
  const items = itemsByArea[area];
  const isLogin = staffArea && (path.endsWith("/login") || path.endsWith("/login/"));

  const dark = staffArea;
  const cls = (active: boolean) =>
    `slow flex items-center gap-3 rounded-md border-l-[3px] px-4 py-2.5 text-[15px] font-semibold ${
      dark
        ? active
          ? "border-haldi bg-white/8 text-white"
          : "border-transparent text-white/65 hover:bg-white/6 hover:text-white"
        : active
          ? "border-brand-600 bg-paper text-brand-600 shadow-[0_1px_0_var(--color-line-strong)]"
          : "border-transparent text-ink/70 hover:bg-paper/70 hover:text-ink"
    }`;

  const initial = (name ?? "?").trim().charAt(0).toUpperCase();

  const brand = (
    <Link href="/" className="flex items-center gap-3">
      <Logo size={dark ? 38 : 44} />
      <span className="leading-tight">
        <span className={`display block text-[24px] ${dark ? "text-white" : "text-ink"}`}>
          LokSetu <span className={`hidden text-[17px] sm:inline ${dark ? "text-white/50" : "text-muted"}`}>लोकसेतू</span>
        </span>
        <span className={`hidden text-[12px] font-medium sm:block ${dark ? "text-white/55" : "text-muted"}`}>
          {PORTAL_LABEL[area]}
        </span>
      </span>
    </Link>
  );

  // Staff sign-in: a plain centred page, no sidebar, so each portal's door looks like its own.
  if (isLogin) {
    return (
      <div className="min-h-screen">
        <header className="flex items-center justify-between bg-navy px-6 py-4 sm:px-10">
          {brand}
          <span className="label hidden !text-white/50 sm:block">Staff entrance · कर्मचारी प्रवेश</span>
        </header>
        <main>{children}</main>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      {/* Small screens: a top bar */}
      <header className={`flex items-center justify-between gap-4 border-b px-5 py-3 lg:hidden ${dark ? "border-white/10 bg-navy" : "border-line-strong bg-canvas"}`}>
        {brand}
        <nav aria-label="Main" className="flex items-center gap-1 overflow-x-auto">
          {items.map((i) => (
            <Link key={i.href} href={i.href} aria-current={i.match?.(path) ? "page" : undefined} className={`${cls(!!i.match?.(path))} !px-3 !py-2 whitespace-nowrap`}>
              {i.label}
            </Link>
          ))}
        </nav>
      </header>

      {/* Large screens: the sidebar */}
      <aside
        className={`sticky top-0 hidden h-screen w-[264px] shrink-0 flex-col px-5 py-7 lg:flex ${
          dark ? "bg-navy" : "border-r border-line-strong bg-[#efe7d6]"
        }`}
      >
        <div className="px-1">{brand}</div>
        <nav aria-label="Main" className="mt-10 flex flex-col gap-1.5">
          {items.map((i) => (
            <Link key={i.href} href={i.href} aria-current={i.match?.(path) ? "page" : undefined} className={cls(!!i.match?.(path))}>
              {i.icon}
              {i.label}
            </Link>
          ))}
        </nav>

        <div className="mt-auto space-y-3">
          {dark && (
            <div className="rounded-md border border-white/12 px-4 py-3.5 text-[12.5px] text-white/65">
              <p className="flex items-center gap-2 font-semibold text-white">
                <i aria-hidden className="inline-block h-2 w-2 rounded-full bg-haldi" /> On the record
              </p>
              <p className="mt-1">Every AI action is written to the register under AI_SYSTEM.</p>
            </div>
          )}
          {!dark && (
            <div className="rounded-md border border-dashed border-verm/50 px-4 py-3.5 text-[13px] text-ink/80">
              <p className="flex items-center gap-2 font-semibold text-verm">
                <Shield size={16} /> A person decides
              </p>
              <p className="mt-1">The AI never closes or rejects a sensitive complaint. An officer does.</p>
            </div>
          )}
          {ready && signedIn ? (
            <div className={`flex items-center gap-3 rounded-md px-3 py-3 ${dark ? "bg-navy-2" : "border border-line-strong bg-paper"}`}>
              {citizen?.picture && !staffArea ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={citizen.picture} alt="" referrerPolicy="no-referrer" className="h-10 w-10 shrink-0 rounded-full" />
              ) : (
                <span className="display grid h-10 w-10 shrink-0 place-items-center rounded-full bg-haldi text-[18px] text-ink">{initial}</span>
              )}
              <span className="min-w-0 flex-1 leading-tight">
                <span className={`block truncate text-[13px] font-semibold ${dark ? "text-white" : "text-ink"}`}>{name}</span>
                <span className={`block text-[11px] capitalize ${dark ? "text-white/60" : "text-muted"}`}>{roleLine}</span>
              </span>
              <button
                onClick={() => {
                  logout();
                  router.replace(SIGN_OUT_TO[area]);
                }}
                aria-label="Sign out"
                title="Sign out"
                className={`slow rounded-lg p-2 ${dark ? "text-white/70 hover:bg-white/10 hover:text-white" : "text-muted hover:bg-brand-50 hover:text-ink"}`}
              >
                <Logout size={18} />
              </button>
            </div>
          ) : (
            ready &&
            area === "citizen" && (
              <Link href="/citizen" className={`${cls(false)} border border-line-strong`}>
                <Info /> Sign in with Google
              </Link>
            )
          )}
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <main>{children}</main>
        <footer className="px-6 pb-8 pt-12 sm:px-10">
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line-strong pt-5 text-[13px] text-muted">
            <p>A HackFusion 4 prototype for Nanded district. All data is synthetic. AI output is a suggestion, never a verified fact.</p>
            <p className="display text-[15px] text-ink/80">लोकसेतू · लोक आणि प्रशासन यांच्यातील पूल</p>
          </div>
        </footer>
      </div>
    </div>
  );
}
