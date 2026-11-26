/**
 * Small dependency-free SVG charts. Single series => no legend (the card title
 * names the series); the series uses the theme accent, text uses text tokens.
 * Each chart has a hover tooltip and an accessible table view.
 */
import { useState, type ReactNode } from "react";
import { useT } from "../../contexts/PreferencesContext";

interface Point {
  label: string;
  value: number;
}

const W = 600;
const H = 220;
const PAD = { top: 16, right: 12, bottom: 28, left: 36 };

function niceMax(v: number) {
  if (v <= 0) return 1;
  const pow = 10 ** Math.floor(Math.log10(v));
  const n = v / pow;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * pow;
}

function TableView({ data, unit }: { data: Point[]; unit?: string }) {
  return (
    <table className="mt-3 w-full text-xs">
      <tbody className="divide-y divide-border">
        {data.map((d) => (
          <tr key={d.label}>
            <td className="py-1 text-muted">{d.label}</td>
            <td className="py-1 text-end tabular-nums text-text">
              {d.value}
              {unit}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ChartFrame({ data, unit, children }: { data: Point[]; unit?: string; children: ReactNode }) {
  const t = useT();
  const [table, setTable] = useState(false);
  if (!data.length) return <p className="py-10 text-center text-sm text-muted">{t("common.empty")}</p>;
  return (
    <div>
      {children}
      <button className="mt-2 text-xs text-muted underline-offset-2 hover:underline" onClick={() => setTable((v) => !v)}>
        {table ? t("common.hide_table") : t("common.show_table")}
      </button>
      {table && <TableView data={data} unit={unit} />}
    </div>
  );
}

function Axis({ max, unit }: { max: number; unit?: string }) {
  const ticks = [0, 0.5, 1].map((f) => f * max);
  const plotH = H - PAD.top - PAD.bottom;
  return (
    <g>
      {ticks.map((v) => {
        const y = PAD.top + plotH - (v / max) * plotH;
        return (
          <g key={v}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y} y2={y} stroke="var(--border)" strokeWidth={1} strokeDasharray={v ? "3 4" : undefined} />
            <text x={PAD.left - 6} y={y + 4} textAnchor="end" fontSize={11} fill="var(--muted)">
              {Math.round(v)}
              {unit}
            </text>
          </g>
        );
      })}
    </g>
  );
}

export function BarChart({ data, unit, max: fixedMax }: { data: Point[]; unit?: string; max?: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = fixedMax ?? niceMax(Math.max(...data.map((d) => d.value), 0));
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const slot = plotW / Math.max(data.length, 1);
  const barW = Math.max(4, Math.min(36, slot - 2));
  const labelEvery = Math.ceil(data.length / 10);
  return (
    <ChartFrame data={data} unit={unit}>
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" onMouseLeave={() => setHover(null)}>
          <Axis max={max} unit={unit} />
          {data.map((d, i) => {
            const h = (d.value / max) * plotH;
            const x = PAD.left + i * slot + (slot - barW) / 2;
            const y = PAD.top + plotH - h;
            const r = Math.min(4, barW / 2, h);
            // bar with rounded data end, square baseline
            const path = h > 0
              ? `M${x},${PAD.top + plotH} V${y + r} Q${x},${y} ${x + r},${y} H${x + barW - r} Q${x + barW},${y} ${x + barW},${y + r} V${PAD.top + plotH} Z`
              : "";
            return (
              <g key={d.label} onMouseEnter={() => setHover(i)}>
                <rect x={PAD.left + i * slot} y={PAD.top} width={slot} height={plotH} fill="transparent" />
                {path && <path d={path} fill="var(--accent)" opacity={hover === null || hover === i ? 1 : 0.45} />}
                {i % labelEvery === 0 && (
                  <text x={x + barW / 2} y={H - 8} textAnchor="middle" fontSize={10} fill="var(--muted)">
                    {d.label.length > 8 ? d.label.slice(5) : d.label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
        {hover !== null && (
          <div
            className="pointer-events-none absolute -translate-x-1/2 rounded-lg border border-border bg-surface px-2 py-1 text-xs shadow"
            style={{ left: `${((PAD.left + (hover + 0.5) * slot) / W) * 100}%`, top: 0 }}
          >
            <div className="text-muted">{data[hover].label}</div>
            <div className="font-semibold tabular-nums text-text">
              {data[hover].value}
              {unit}
            </div>
          </div>
        )}
      </div>
    </ChartFrame>
  );
}

export function LineChart({ data, unit, max: fixedMax }: { data: Point[]; unit?: string; max?: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = fixedMax ?? niceMax(Math.max(...data.map((d) => d.value), 0));
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (data.length === 1 ? plotW / 2 : (i / (data.length - 1)) * plotW);
  const y = (v: number) => PAD.top + plotH - (v / max) * plotH;
  const line = data.map((d, i) => `${i ? "L" : "M"}${x(i)},${y(d.value)}`).join(" ");
  const area = `${line} L${x(data.length - 1)},${PAD.top + plotH} L${x(0)},${PAD.top + plotH} Z`;
  return (
    <ChartFrame data={data} unit={unit}>
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="h-auto w-full"
          role="img"
          onMouseLeave={() => setHover(null)}
          onMouseMove={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const px = ((e.clientX - rect.left) / rect.width) * W;
            const idx = Math.round(((px - PAD.left) / plotW) * (data.length - 1));
            setHover(Math.max(0, Math.min(data.length - 1, idx)));
          }}
        >
          <Axis max={max} unit={unit} />
          <path d={area} fill="var(--accent)" opacity={0.1} />
          <path d={line} fill="none" stroke="var(--accent)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          {hover !== null && (
            <g>
              <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + plotH} stroke="var(--muted)" strokeWidth={1} />
              <circle cx={x(hover)} cy={y(data[hover].value)} r={5} fill="var(--accent)" stroke="var(--surface)" strokeWidth={2} />
            </g>
          )}
          {[0, data.length - 1].filter((v, i, a) => a.indexOf(v) === i).map((i) => (
            <text key={i} x={x(i)} y={H - 8} textAnchor={i === 0 ? "start" : "end"} fontSize={10} fill="var(--muted)">
              {data[i].label}
            </text>
          ))}
        </svg>
        {hover !== null && (
          <div
            className="pointer-events-none absolute -translate-x-1/2 rounded-lg border border-border bg-surface px-2 py-1 text-xs shadow"
            style={{ left: `${(x(hover) / W) * 100}%`, top: 0 }}
          >
            <div className="text-muted">{data[hover].label}</div>
            <div className="font-semibold tabular-nums text-text">
              {data[hover].value}
              {unit}
            </div>
          </div>
        )}
      </div>
    </ChartFrame>
  );
}

/** Horizontal accuracy bars (correct / total) with the value as text. */
export function RatioBars({ rows }: { rows: { label: string; correct: number; total: number }[] }) {
  const t = useT();
  if (!rows.length) return <p className="py-6 text-center text-sm text-muted">{t("common.empty")}</p>;
  return (
    <ul className="space-y-3">
      {rows.map((r) => {
        const pct = r.total ? Math.round((r.correct / r.total) * 100) : 0;
        return (
          <li key={r.label}>
            <div className="mb-1 flex justify-between text-xs">
              <span className="text-text">{r.label}</span>
              <span className="tabular-nums text-muted">
                {pct}% · {r.correct}/{r.total}
              </span>
            </div>
            <div className="h-2 rounded-full bg-surface-2">
              <div className="h-2 rounded-full bg-accent" style={{ width: `${pct}%` }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
