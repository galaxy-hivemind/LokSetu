"use client";

import { useEffect, useState } from "react";

/** Current time, refreshed every minute. Null until mounted (keeps prerendering deterministic). */
export function useNow(intervalMs = 60_000): number | null {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick, 0);
    const id = setInterval(tick, intervalMs);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [intervalMs]);
  return now;
}

interface Polled<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
}

/**
 * Loads data with `fetcher` (pass a stable, memoised function), optionally refreshing on an
 * interval. `reload()` fetches again immediately.
 */
export function usePoll<T>(fetcher: () => Promise<T>, intervalMs = 0): Polled<T> {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({
    data: null,
    error: null,
    loading: true,
  });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let alive = true;
    const run = () =>
      fetcher()
        .then((data) => alive && setState({ data, error: null, loading: false }))
        .catch((e: Error) => alive && setState((s) => ({ ...s, error: e.message, loading: false })));
    void run();
    const id = intervalMs > 0 ? setInterval(run, intervalMs) : undefined;
    return () => {
      alive = false;
      if (id) clearInterval(id);
    };
  }, [fetcher, intervalMs, tick]);

  return { ...state, reload: () => setTick((t) => t + 1) };
}

/** Counts up to `target` slowly. Shows the final value straight away for reduced motion. */
export function useCountUp(target: number, ms = 1600): number {
  const [value, setValue] = useState(0);
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const start = performance.now();
    let raf = 0;
    const tick = (t: number) => {
      const p = reduce ? 1 : Math.min(1, (t - start) / ms);
      setValue(Math.round(target * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return value;
}
