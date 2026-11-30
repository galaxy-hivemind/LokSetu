"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, session, UNAUTHORIZED_EVENT } from "./api";
import type { Role, User } from "./types";

interface TokenOut {
  access_token: string;
  user: User;
}

interface AuthState {
  user: User | null;
  /** False until the stored session has been checked with the server. */
  ready: boolean;
  login: (username: string, password: string) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let alive = true;
    const done = (u: User | null) => {
      if (alive) {
        setUser(u);
        setReady(true);
      }
    };
    if (!session.token) {
      done(null);
    } else {
      api<User>("/auth/me")
        .then(done)
        .catch(() => {
          session.clear();
          done(null);
        });
    }
    const onExpired = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, onExpired);
    return () => {
      alive = false;
      window.removeEventListener(UNAUTHORIZED_EVENT, onExpired);
    };
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const out = await api<TokenOut>("/auth/login", { method: "POST", body: { username, password } });
    session.set(out.access_token);
    setUser(out.user);
    return out.user;
  }, []);

  const logout = useCallback(() => {
    session.clear();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, ready, login, logout }), [user, ready, login, logout]);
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
