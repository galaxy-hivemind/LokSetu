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
  home: "Every voice heard. Every grievance addressed.",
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
    `slow flex items-center gap-3 rounded-xl px-4 py-3 text-[14px] font-semibold ${
      dark
        ? active
          ? "bg-brand-600 text-white shadow-[0_8px_20px_-8px_rgba(61,99,232,0.8)]"
          : "text-white/70 hover:bg-white/10 hover:text-white"
        : active
          ? "bg-brand-50 text-brand-600"
          : "text-ink/75 hover:bg-brand-50/70 hover:text-ink"
    }`;

  const initial = (name ?? "?").trim().charAt(0).toUpperCase();

  const brand = (
    <Link href="/" className="flex items-center gap-3">
      <Logo size={dark ? 38 : 44} />
      <span className="leading-tight">
        <span className={`display block text-[22px] ${dark ? "text-white" : "text-ink"}`}>LokSetu</span>
        <span className={`block text-[11px] font-medium ${dark ? "text-white/60" : "text-muted"}`}>
          {PORTAL_LABEL[area]}
        </span>
      </span>
    </Link>
  );

  // Staff sign-in: a plain centred page, no sidebar, so each portal's door looks like its own.
  if (isLogin) {
    return (
      <div className="min-h-screen">
        <header className="flex items-center justify-between px-6 py-5 sm:px-10">{brand}</header>
        <main>{children}</main>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      {/* Small screens: a top bar */}
      <header className={`flex items-center justify-between gap-4 px-5 py-3 lg:hidden ${dark ? "bg-navy" : "bg-white/80 backdrop-blur"}`}>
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
          dark ? "bg-navy" : "border-r border-line-strong/50 bg-white/70 backdrop-blur"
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
            <div className="rounded-2xl bg-navy-2 px-4 py-3.5 text-[12px] text-white/70">
              <p className="flex items-center gap-2 font-semibold text-white">
                <i aria-hidden className="inline-block h-2 w-2 rounded-full bg-[#34d399]" /> System online
              </p>
              <p className="mt-1">Every AI action is recorded under AI_SYSTEM.</p>
            </div>
          )}
          {!dark && (
            <div className="rounded-2xl bg-brand-50 px-4 py-3.5 text-[12px] text-brand-700">
              <p className="flex items-center gap-2 font-semibold">
                <Shield size={16} /> A person decides
              </p>
              <p className="mt-1 text-brand-700/80">AI never closes or rejects a sensitive case.</p>
            </div>
          )}
          {ready && signedIn ? (
            <div className={`flex items-center gap-3 rounded-2xl px-3 py-3 ${dark ? "bg-navy-2" : "bg-white shadow-card"}`}>
              {citizen?.picture && !staffArea ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={citizen.picture} alt="" referrerPolicy="no-referrer" className="h-10 w-10 shrink-0 rounded-full" />
              ) : (
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-brand-600 text-[15px] font-bold text-white">{initial}</span>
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
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line-strong/60 pt-5 text-[12px] text-muted">
            <p>A hackathon prototype. All data is synthetic. AI output is a suggestion, never a verified fact.</p>
            <p className="font-semibold text-brand-600">लोकसेतू · the bridge between people and administration</p>
          </div>
        </footer>
      </div>
    </div>
  );
}
