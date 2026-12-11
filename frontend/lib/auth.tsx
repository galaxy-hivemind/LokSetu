"use client";

import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, portalOf, session, UNAUTHORIZED_EVENT, type Portal } from "./api";
import type { Citizen, Role, User } from "./types";

interface StaffToken {
  access_token: string;
  user: User;
}
interface CitizenToken {
  access_token: string;
  citizen: Citizen;
}

interface AuthState {
  /** The portal this page belongs to: citizen, officer or supervisor. */
  portal: Portal;
  /** The signed-in staff member (officer and supervisor portals), or null. */
  user: User | null;
  /** The signed-in citizen (citizen portal), or null. */
  citizen: Citizen | null;
  /** False until the stored session has been checked with the server. */
  ready: boolean;
  /** Officer / supervisor sign-in: username and password, for the portal you are on. */
  login: (username: string, password: string) => Promise<User>;
  /** Citizen sign-in with the ID token Google gave the browser. */
  loginWithGoogle: (credential: string) => Promise<Citizen>;
  /** Demo: enter a seeded officer, supervisor or admin account with one click (no password). */
  demoLogin: (username: string) => Promise<User>;
  /** Demo: sign in as the demo citizen. */
  demoCitizen: () => Promise<Citizen>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const portal = portalOf(path);
  const [user, setUser] = useState<User | null>(null);
  const [citizen, setCitizen] = useState<Citizen | null>(null);
  // The portal whose stored session has been checked; `ready` is false while we cross into another.
  const [checked, setChecked] = useState<Portal | null>(null);
  const ready = checked === portal;

  // Each portal has its own session: re-check it whenever the person crosses into another portal.
  useEffect(() => {
    let alive = true;
    const done = (u: User | null, c: Citizen | null) => {
      if (!alive) return;
      setUser(u);
      setCitizen(c);
      setChecked(portal);
    };
    if (!session.token) {
      done(null, null);
    } else if (portal === "citizen") {
      api<Citizen>("/auth/citizen/me")
        .then((c) => done(null, c))
        .catch(() => {
          session.clear("citizen");
          done(null, null);
        });
    } else {
      // Show the page straight away with the remembered profile; the server check follows.
      const cached = session.staff;
      if (cached) queueMicrotask(() => done(JSON.parse(cached) as User, null));
      api<User>("/auth/me")
        .then((u) => {
          session.remember(u, portal);
          done(u, null);
        })
        .catch(() => {
          session.clear(portal);
          done(null, null);
        });
    }
    const onExpired = () => {
      setUser(null);
      setCitizen(null);
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onExpired);
    return () => {
      alive = false;
      window.removeEventListener(UNAUTHORIZED_EVENT, onExpired);
    };
  }, [portal]);

  const login = useCallback(
    async (username: string, password: string) => {
      const out = await api<StaffToken>("/auth/login", {
        method: "POST",
        body: { username, password, portal: portal === "citizen" ? undefined : portal },
      });
      session.set(out.access_token, portal);
      session.remember(out.user, portal);
      setUser(out.user);
      return out.user;
    },
    [portal],
  );

  const loginWithGoogle = useCallback(async (credential: string) => {
    const out = await api<CitizenToken>("/auth/google", { method: "POST", body: { credential } });
    session.set(out.access_token, "citizen");
    setCitizen(out.citizen);
    return out.citizen;
  }, []);

  const demoLogin = useCallback(
    async (username: string) => {
      const out = await api<StaffToken>("/auth/demo/staff", { method: "POST", body: { username, portal } });
      session.set(out.access_token, portal);
      session.remember(out.user, portal);
      setUser(out.user);
      return out.user;
    },
    [portal],
  );

  const demoCitizen = useCallback(async () => {
    const out = await api<CitizenToken>("/auth/demo/citizen", { method: "POST" });
    session.set(out.access_token, "citizen");
    setCitizen(out.citizen);
    return out.citizen;
  }, []);

  const logout = useCallback(() => {
    session.clear(portal);
    setUser(null);
    setCitizen(null);
  }, [portal]);

  const value = useMemo(
    () => ({ portal, user, citizen, ready, login, loginWithGoogle, demoLogin, demoCitizen, logout }),
    [portal, user, citizen, ready, login, loginWithGoogle, demoLogin, demoCitizen, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export const STAFF_HOME: Record<Role, string> = {
  officer: "/officer",
  supervisor: "/supervisor",
  admin: "/supervisor",
  agent: "/officer",
};
