"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Arrow, Logo } from "@/components/icons";
import { Button, ErrorNote, inputCls } from "@/components/ui";
import { STAFF_HOME, useAuth } from "@/lib/auth";

export default function LoginPage() {
  const { login, user } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await login(username.trim(), password);
      // Return to the page that asked for sign-in, when it is one of ours.
      const next = new URLSearchParams(window.location.search).get("next");
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : STAFF_HOME[u.role]);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md px-6 pb-8 pt-16 sm:px-10">
      <div className="card rise p-8 sm:p-10">
      <Logo size={52} />
      <p className="label mt-6">Staff sign in</p>
      <h1 className="display mt-1 text-[clamp(2rem,6vw,2.6rem)]" style={{ "--d": "120ms" } as React.CSSProperties}>
        Welcome back.
      </h1>
      <p className="mt-3 text-[14px] text-muted" style={{ "--d": "260ms" } as React.CSSProperties}>
        For officers, supervisors and administrators. Citizens do not need an account: file a complaint and keep the access code you are given.
      </p>

      {user ? (
        <p className="fade mt-10 text-[14px]">You are signed in as {user.display_name}.</p>
      ) : (
        <form onSubmit={submit} className="mt-8 space-y-6" style={{ "--d": "420ms" } as React.CSSProperties}>
          <div>
            <label className="label block" htmlFor="username">
              Username
            </label>
            <input
              id="username"
              className={inputCls}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
            />
          </div>
          <div>
            <label className="label block" htmlFor="password">
              Password
            </label>
            <input
              id="password"
              type="password"
              className={inputCls}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
          </div>
          <ErrorNote message={error} />
          <Button type="submit" disabled={busy || !username.trim() || !password} className="w-full py-3.5 text-[14px]">
            {busy ? "Signing in…" : "Sign in"} <Arrow size={15} />
          </Button>
        </form>
      )}
      </div>
    </div>
  );
}
