"use client";

/** Small, dependency-free SVG charts for the dashboard. They draw from live data and animate in slowly. */

export interface Series {
  label: string;
  color: string;
  values: number[];
}

export function LineChart({ labels, series }: { labels: string[]; series: Series[] }) {
  const W = 640;
  const H = 230;
  const pad = { l: 36, r: 14, t: 14, b: 30 };
  const max = Math.max(4, ...series.flatMap((s) => s.values));
  const top = Math.ceil(max / 4) * 4;
  const x = (i: number) => pad.l + (i * (W - pad.l - pad.r)) / Math.max(1, labels.length - 1);
  const y = (v: number) => pad.t + (1 - v / top) * (H - pad.t - pad.b);
  const ticks = [0, 1, 2, 3, 4].map((k) => (top * k) / 4);

  return (
    <div>
      <div className="flex gap-5 text-[12px] font-semibold text-muted">
        {series.map((s) => (
          <span key={s.label} className="inline-flex items-center gap-2">
            <i aria-hidden className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: s.color }} /> {s.label}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Chart of ${series.map((s) => s.label).join(" and ")} over the last ${labels.length} days`} className="mt-3 h-auto w-full">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#e4e9f5" strokeDasharray="3 5" />
            <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#8a95b3">
              {Math.round(t)}
            </text>
          </g>
        ))}
        {labels.map((l, i) => (
          <text key={l + i} x={x(i)} y={H - 8} textAnchor="middle" fontSize="11" fill="#8a95b3">
            {l}
          </text>
        ))}
        {series.map((s) => {
          const d = s.values.map((v, i) => `${i === 0 ? "M" : "L"}${x(i)} ${y(v)}`).join(" ");
          const area = `${d} L${x(s.values.length - 1)} ${y(0)} L${x(0)} ${y(0)} Z`;
          return (
            <g key={s.label} className="fade" style={{ "--d": "300ms" } as React.CSSProperties}>
              <path d={area} fill={s.color} opacity="0.08" />
              <path d={d} fill="none" stroke={s.color} strokeWidth="2.6" strokeLinejoin="round" strokeLinecap="round" />
              {s.values.map((v, i) => (
                <circle key={i} cx={x(i)} cy={y(v)} r="4" fill="#fff" stroke={s.color} strokeWidth="2.4">
                  <title>{`${s.label}, ${labels[i]}: ${v}`}</title>
                </circle>
              ))}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export interface Slice {
  label: string;
  value: number;
  color: string;
}

export function Donut({ slices, centerLabel }: { slices: Slice[]; centerLabel: string }) {
  const total = slices.reduce((a, s) => a + s.value, 0);
  const R = 52;
  const C = 2 * Math.PI * R;
  let offset = 0;
  return (
    <div className="flex flex-wrap items-center gap-x-8 gap-y-5">
      <svg viewBox="0 0 140 140" className="h-40 w-40 shrink-0" role="img" aria-label={`${total} ${centerLabel}: ${slices.map((s) => `${s.label} ${s.value}`).join(", ")}`}>
        <circle cx="70" cy="70" r={R} fill="none" stroke="#eef1f8" strokeWidth="18" />
        {total > 0 &&
          slices
            .filter((s) => s.value > 0)
            .map((s) => {
              const len = (s.value / total) * C;
              const el = (
                <circle
                  key={s.label}
                  cx="70"
                  cy="70"
                  r={R}
                  fill="none"
                  stroke={s.color}
                  strokeWidth="18"
                  strokeDasharray={`${Math.max(0, len - 2)} ${C - Math.max(0, len - 2)}`}
                  strokeDashoffset={-offset}
                  transform="rotate(-90 70 70)"
                  className="fade"
                >
                  <title>{`${s.label}: ${s.value}`}</title>
                </circle>
              );
              offset += len;
              return el;
            })}
        <text x="70" y="68" textAnchor="middle" fontSize="26" fontWeight="800" fill="#0f1b3d">
          {total}
        </text>
        <text x="70" y="86" textAnchor="middle" fontSize="11" fill="#5f6b8a">
          {centerLabel}
        </text>
      </svg>
      <ul className="min-w-[10rem] flex-1 space-y-2.5 text-[13px]">
        {slices.map((s) => (
          <li key={s.label} className="flex items-center gap-2.5">
            <i aria-hidden className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: s.color }} />
            <span className="flex-1">{s.label}</span>
            <span className="num font-bold">{s.value}</span>
            <span className="num w-10 text-right text-muted">{total ? Math.round((s.value / total) * 100) : 0}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
