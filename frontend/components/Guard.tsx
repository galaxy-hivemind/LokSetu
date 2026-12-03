"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";

/** Shows its children only to people signed in to THIS portal with one of the roles; others go to its sign-in. */
export function RequireRole({ roles, children }: { roles: Role[]; children: React.ReactNode }) {
  const { user, ready, portal } = useAuth();
  const router = useRouter();
  const path = usePathname();

  useEffect(() => {
    if (ready && !user) router.replace(`/${portal}/login?next=${encodeURIComponent(path)}`);
  }, [ready, user, router, path, portal]);

  if (!ready || !user) {
    return <p className="fade mx-auto max-w-[1400px] px-6 py-24 text-[14px] font-medium text-muted sm:px-10">Checking your sign-in…</p>;
  }
  if (!roles.includes(user.role)) {
    return (
      <div className="card rise mx-auto my-16 max-w-xl p-8 sm:p-10">
        <p className="label">Not allowed</p>
        <h1 className="display mt-3 text-[clamp(2rem,5vw,3rem)]">This portal is for other roles.</h1>
        <p className="mt-4 text-[15px] text-muted">
          You are signed in as {user.display_name} ({user.role}). Ask an administrator if you need different access.
        </p>
        <Link href="/" className="mt-6 inline-block text-[14px] font-semibold text-brand-600">
          Back to LokSetu home
        </Link>
      </div>
    );
  }
  return <>{children}</>;
}
