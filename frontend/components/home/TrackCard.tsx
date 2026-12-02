"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Arrow, Search } from "@/components/icons";
import { Button, Tile } from "@/components/ui";

/** Starts tracking from the home page. Only the reference number travels in the address: the access code is asked for next. */
export function TrackCard() {
  const router = useRouter();
  const [ref, setRef] = useState("");
  return (
    <form
      className="card rise p-7"
      style={{ "--d": "250ms" } as React.CSSProperties}
      onSubmit={(e) => {
        e.preventDefault();
        const clean = ref.trim().toUpperCase();
        router.push(clean ? `/track?ref=${encodeURIComponent(clean)}` : "/track");
      }}
    >
      <div className="flex items-center gap-3">
        <Tile tone="brand">
          <Search />
        </Tile>
        <h2 className="display text-[22px]">Track your complaint</h2>
      </div>
      <p className="mt-3 text-[14px] text-muted">Enter your reference number. You will be asked for your access code next.</p>
      <div className="mt-5 flex gap-3">
        <label className="sr-only" htmlFor="home-ref">
          Reference number
        </label>
        <input id="home-ref" className="field" placeholder="e.g. LS-2026-000001" value={ref} onChange={(e) => setRef(e.target.value)} autoComplete="off" />
        <Button type="submit">
          Track <Arrow size={15} />
        </Button>
      </div>
    </form>
  );
}
