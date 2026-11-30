export function fmtDate(iso: string): string {
  return new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z").toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function fmtTime(iso: string): string {
  return new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z").toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Days until a due date (negative when overdue), rounded to one decimal. */
export function daysLeft(iso: string, now: number): number {
  const due = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z").getTime();
  return Math.round(((due - now) / 86_400_000) * 10) / 10;
}

export const pct = (v: number | null | undefined) => (v == null ? "n/a" : `${Math.round(v * 100)}%`);

export const title = (s: string) => s.replace(/_/g, " ").toLowerCase().replace(/^\w|\s\w/g, (c) => c.toUpperCase());
