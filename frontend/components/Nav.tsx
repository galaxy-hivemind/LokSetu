"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { Grid, Help, Home, Info, List, Logo, Logout, Search, Shield } from "@/components/icons";

type Item = { href: string; label: string; icon: React.ReactNode; match?: (p: string) => boolean };

/**
 * The app shell. Citizens and visitors get a light sidebar; staff pages get the dark navy one
 * with only the places their role can open. On small screens it collapses to a top bar.
 */
export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { user, ready, logout } = useAuth();
  const staffArea = path.startsWith("/officer") || path.startsWith("/supervisor");
  const isStaff = !!user && ["officer", "supervisor", "admin", "agent"].includes(user.role);
  const isLead = !!user && ["supervisor", "admin"].includes(user.role);

  const publicItems: Item[] = [
    { href: "/", label: "Home", icon: <Home />, match: (p) => p === "/" },
    { href: "/citizen", label: "File a complaint", icon: <List />, match: (p) => p.startsWith("/citizen") },
    { href: "/track", label: "Track complaint", icon: <Search />, match: (p) => p.startsWith("/track") },
  ];
  const staffItems: Item[] = [];
  if (isStaff) staffItems.push({ href: "/officer", label: "Complaints queue", icon: <List />, match: (p) => p.startsWith("/officer") });
  if (isLead) staffItems.push({ href: "/supervisor", label: "District dashboard", icon: <Grid />, match: (p) => p.startsWith("/supervisor") });
  const items = staffArea ? [...staffItems, { href: "/citizen", label: "Citizen portal", icon: <Help />, match: () => false }] : publicItems;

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

  const initial = (user?.display_name ?? "?").trim().charAt(0).toUpperCase();

  const brand = (
    <Link href="/" className="flex items-center gap-3">
      <Logo size={dark ? 38 : 44} />
      <span className="leading-tight">
        <span className={`display block text-[22px] ${dark ? "text-white" : "text-ink"}`}>LokSetu</span>
        <span className={`block text-[11px] font-medium ${dark ? "text-white/60" : "text-muted"}`}>
          {dark ? (user?.role === "officer" ? "Officer portal" : "Control room") : "Every voice heard. Every grievance addressed."}
        </span>
      </span>
    </Link>
  );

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
          {ready && user ? (
            <div className={`flex items-center gap-3 rounded-2xl px-3 py-3 ${dark ? "bg-navy-2" : "bg-white shadow-card"}`}>
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-brand-600 text-[15px] font-bold text-white">{initial}</span>
              <span className="min-w-0 flex-1 leading-tight">
                <span className={`block truncate text-[13px] font-semibold ${dark ? "text-white" : "text-ink"}`}>{user.display_name}</span>
                <span className={`block text-[11px] capitalize ${dark ? "text-white/60" : "text-muted"}`}>{user.role}</span>
              </span>
              <button
                onClick={() => {
                  logout();
                  router.replace("/");
                }}
                aria-label="Sign out"
                title="Sign out"
                className={`slow rounded-lg p-2 ${dark ? "text-white/70 hover:bg-white/10 hover:text-white" : "text-muted hover:bg-brand-50 hover:text-ink"}`}
              >
                <Logout size={18} />
              </button>
            </div>
          ) : (
            ready && (
              <Link href="/login" className={`${cls(path.startsWith("/login"))} border ${dark ? "border-white/15" : "border-line-strong"}`}>
                <Info /> Staff sign in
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
