"use client";

import { useEffect, useRef, useState } from "react";

const CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID;

interface Gis {
  accounts: {
    id: {
      initialize: (o: { client_id: string; callback: (r: { credential: string }) => void; ux_mode?: string }) => void;
      renderButton: (el: HTMLElement, o: Record<string, unknown>) => void;
    };
  };
}

declare global {
  interface Window {
    google?: Gis;
  }
}

let loading: Promise<void> | null = null;
function loadGis(): Promise<void> {
  if (window.google) return Promise.resolve();
  loading ??= new Promise<void>((ok, fail) => {
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client";
    s.async = true;
    s.onload = () => ok();
    s.onerror = () => {
      loading = null;
      fail(new Error("Could not load Google sign-in. Check your connection."));
    };
    document.head.appendChild(s);
  });
  return loading;
}

/** Google's own sign-in button. It hands us an ID token, which the server checks before issuing a session. */
export function GoogleButton({ onCredential, onError }: { onCredential: (credential: string) => void; onError: (m: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);
  // Keep the latest callbacks without re-initialising Google's button on every render.
  const cb = useRef({ onCredential, onError });
  useEffect(() => {
    cb.current = { onCredential, onError };
  });

  useEffect(() => {
    if (!CLIENT_ID) return;
    let alive = true;
    loadGis()
      .then(() => {
        if (!alive || !box.current || !window.google) return;
        window.google.accounts.id.initialize({
          client_id: CLIENT_ID,
          callback: (r) => cb.current.onCredential(r.credential),
        });
        window.google.accounts.id.renderButton(box.current, {
          type: "standard",
          theme: "outline",
          size: "large",
          shape: "pill",
          text: "continue_with",
          width: 300,
        });
        setReady(true);
      })
      .catch((e: Error) => cb.current.onError(e.message));
    return () => {
      alive = false;
    };
  }, []);

  if (!CLIENT_ID) {
    return (
      <p className="rounded-xl bg-ochre-bg px-4 py-3 text-[13px] text-ochre">
        Google sign-in is not set up on this site yet (NEXT_PUBLIC_GOOGLE_CLIENT_ID is missing).
      </p>
    );
  }
  return (
    <div className="min-h-[44px]">
      <div ref={box} />
      {!ready && <p className="text-[13px] text-muted">Loading Google sign-in…</p>}
    </div>
  );
}
