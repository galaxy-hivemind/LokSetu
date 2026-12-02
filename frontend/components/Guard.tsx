"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";

/** Shows its children only to signed-in people with one of the roles; sends everyone else to sign in. */
export function RequireRole({ roles, children }: { roles: Role[]; children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const router = useRouter();
  const path = usePathname();

  useEffect(() => {
    if (ready && !user) router.replace(`/login?next=${encodeURIComponent(path)}`);
  }, [ready, user, router, path]);

  if (!ready || !user) {
    return <p className="fade mx-auto max-w-[1400px] px-6 py-24 text-[14px] font-medium text-muted sm:px-10">Checking your sign-in…</p>;
  }
  if (!roles.includes(user.role)) {
    return (
      <div className="card rise mx-auto my-16 max-w-xl p-8 sm:p-10">
        <p className="label">Not allowed</p>
        <h1 className="display mt-3 text-[clamp(2rem,5vw,3rem)]">This page is for other roles.</h1>
        <p className="mt-4 text-[15px] text-muted">
          You are signed in as {user.display_name} ({user.role}). Ask an administrator if you need different access.
        </p>
      </div>
    );
  }
  return <>{children}</>;
}
