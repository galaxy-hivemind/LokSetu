"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";

export function Nav() {
  const path = usePathname();
  const router = useRouter();
  const { user, ready, logout } = useAuth();

  // Staff only see the places their role can open. Citizens see just the citizen portal.
  const links = [{ href: "/citizen", label: "Citizen" }];
  if (user && ["officer", "supervisor", "admin", "agent"].includes(user.role)) links.push({ href: "/officer", label: "Officer" });
  if (user && ["supervisor", "admin"].includes(user.role)) links.push({ href: "/supervisor", label: "Supervisor" });

  return (
    <header className="fade mx-auto w-full max-w-[1400px] px-6 sm:px-10">
      <nav aria-label="Main" className="flex items-baseline gap-10 border-b border-line py-5">
        <Link href="/" className="flex items-baseline gap-3">
          <span className="display text-[28px]">LokSetu</span>
          <span className="display hidden text-[16px] italic text-muted sm:inline">लोकसेतू</span>
        </Link>
        <ul className="ml-auto flex items-baseline gap-8 text-[13px]">
          {links.map((l) => (
            <li key={l.href}>
              <Link
                href={l.href}
                aria-current={path.startsWith(l.href) ? "page" : undefined}
                className={`u-link pb-1 ${path.startsWith(l.href) ? "text-ink" : "text-muted hover:text-ink"}`}
              >
                {l.label}
              </Link>
            </li>
          ))}
          {ready && user && (
            <li className="flex items-baseline gap-4 border-l border-line pl-8">
              <span className="text-muted">
                {user.display_name} <span className="label !tracking-[0.1em]">{user.role}</span>
              </span>
              <button
                onClick={() => {
                  logout();
                  router.replace("/");
                }}
                className="u-link pb-1 text-muted hover:text-ink"
              >
                Sign out
              </button>
            </li>
          )}
          {ready && !user && (
            <li className="border-l border-line pl-8">
              <Link
                href="/login"
                aria-current={path.startsWith("/login") ? "page" : undefined}
                className="u-link pb-1 text-muted hover:text-ink"
              >
                Staff sign in
              </Link>
            </li>
          )}
        </ul>
      </nav>
    </header>
  );
}
