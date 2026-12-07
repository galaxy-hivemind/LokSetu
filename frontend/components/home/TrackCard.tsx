"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Arrow } from "@/components/icons";
import { Button } from "@/components/ui";

/** Starts tracking from the home page. Only the reference number travels in the address: the access code is asked for next. */
export function TrackCard() {
  const router = useRouter();
  const [ref, setRef] = useState("");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const clean = ref.trim().toUpperCase();
        router.push(clean ? `/track?ref=${encodeURIComponent(clean)}` : "/track");
      }}
    >
      <label className="label" htmlFor="home-ref">
        Have a complaint number? Track it
      </label>
      <div className="mt-2.5 flex gap-2">
        <input
          id="home-ref"
          className="field mono !text-[15px] uppercase"
          placeholder="000001 or LS-2026-000001"
          value={ref}
          onChange={(e) => setRef(e.target.value)}
          autoComplete="off"
        />
        <Button type="submit">
          Track <Arrow size={15} />
        </Button>
      </div>
      <p className="mt-2 text-[13px] text-muted">The six digits read out on a phone call are enough. You will be asked for your access code next.</p>
    </form>
  );
}
