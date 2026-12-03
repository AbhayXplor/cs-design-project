import { useEffect, useRef, type ReactNode } from "react";
import type { Tier } from "../types";
import { num } from "../lib/format";

export function Section({
  index,
  title,
  meta,
  children,
}: {
  index?: string;
  title: string;
  meta?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="section">
      <div className="sechead">
        {index && <span className="num-idx">{index}</span>}
        <h2>{title}</h2>
        {meta && <span className="meta">{meta}</span>}
      </div>
      {children}
    </section>
  );
}

export function Panel({
  title,
  right,
  children,
  pad = true,
  style,
}: {
  title?: ReactNode;
  right?: ReactNode;
  children: ReactNode;
  pad?: boolean;
  style?: React.CSSProperties;
}) {
  return (
    <div className="panel" style={style}>
      {(title || right) && (
        <div className="panel-head">
          <span>{title}</span>
          {right && <span style={{ letterSpacing: 0, textTransform: "none" }}>{right}</span>}
        </div>
      )}
      <div style={pad ? { padding: 16 } : undefined}>{children}</div>
    </div>
  );
}

export function Pill({ tone = "neutral", children }: { tone?: "green" | "amber" | "red" | "neutral"; children: ReactNode }) {
  return (
    <span className={`pill ${tone}`}>
      <i className="dot" />
      {children}
    </span>
  );
}

export function Bar({ value, tone = "accent" }: { value: number; tone?: "green" | "amber" | "red" | "accent" }) {
  return (
    <div className={`bar ${tone}`}>
      <i style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Stat({ label, value, unit, note }: { label: string; value: ReactNode; unit?: string; note?: string }) {
  return (
    <div>
      <div className="tiny">{label}</div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 4, marginTop: 4 }}>
        <span className="num" style={{ fontSize: 24, lineHeight: 1.05 }}>
          {value}
        </span>
        {unit && <span className="tiny" style={{ letterSpacing: ".06em" }}>{unit}</span>}
      </div>
      {note && <div className="small" style={{ marginTop: 3, fontSize: 11.5 }}>{note}</div>}
    </div>
  );
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      <div className="h3">{title}</div>
      {children && <div className="small" style={{ maxWidth: 46 + "ch", margin: "4px auto 0" }}>{children}</div>}
      {action && <div style={{ marginTop: 14 }}>{action}</div>}
    </div>
  );
}

/** Half-circle instrument gauge with 51 ticks and a needle. */
export function Gauge({ score, tier, size = 190 }: { score: number | null; tier: Tier; size?: number }) {
  const cx = 100;
  const cy = 96;
  const r = 76;
  const val = score === null ? null : Math.max(0, Math.min(100, score));
  const angle = (v: number) => Math.PI - (v / 100) * Math.PI;
  const pt = (v: number, radius: number) => [cx + radius * Math.cos(angle(v)), cy - radius * Math.sin(angle(v))];

  const ticks = Array.from({ length: 51 }, (_, i) => i * 2);
  const tone = tier === "green" ? "var(--green)" : tier === "amber" ? "var(--amber)" : tier === "red" ? "var(--red)" : "var(--muted-dim)";
  const needle = val === null ? null : pt(val, r - 12);
  const arcStart = pt(0, r);
  const arcEnd = pt(100, r);

  return (
    <svg width={size} height={size * 0.62} viewBox="0 0 200 124" role="img" aria-label={`readiness ${score ?? "not assessed"}`}>
      <path d={`M ${arcStart[0]} ${arcStart[1]} A ${r} ${r} 0 0 1 ${arcEnd[0]} ${arcEnd[1]}`} fill="none" stroke="var(--rule)" strokeWidth="1" />
      {ticks.map((t) => {
        const major = t % 20 === 0;
        const [x1, y1] = pt(t, r - (major ? 9 : 5));
        const [x2, y2] = pt(t, r - 1);
        return <line key={t} x1={x1} y1={y1} x2={x2} y2={y2} stroke={major ? "var(--rule-strong)" : "var(--rule)"} strokeWidth={major ? 1.1 : 0.8} />;
      })}
      {val !== null && (
        <>
          <path
            d={`M ${pt(0, r - 14)[0]} ${pt(0, r - 14)[1]} A ${r - 14} ${r - 14} 0 0 1 ${pt(val, r - 14)[0]} ${pt(val, r - 14)[1]}`}
            fill="none"
            stroke={tone}
            strokeWidth="2.4"
          />
          <line x1={cx} y1={cy} x2={needle![0]} y2={needle![1]} stroke="var(--ink)" strokeWidth="1.5" />
        </>
      )}
      <circle cx={cx} cy={cy} r="2.4" fill="var(--ink)" />
      <text x={cx} y={cy - 26} textAnchor="middle" fontFamily="var(--mono)" fontSize="30" fill="var(--ink)" letterSpacing="-1">
        {score === null ? "—" : Math.round(score)}
      </text>
      <text x={pt(0, r + 10)[0]} y={cy + 12} textAnchor="middle" fontFamily="var(--mono)" fontSize="7.5" fill="var(--muted)">0</text>
      <text x={pt(100, r + 10)[0]} y={cy + 12} textAnchor="middle" fontFamily="var(--mono)" fontSize="7.5" fill="var(--muted)">100</text>
    </svg>
  );
}

export function Sparkline({ values, height = 34, tone = "var(--ink)" }: { values: number[]; height?: number; tone?: string }) {
  if (values.length === 0) return <div style={{ height }} />;
  const w = 100;
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 100);
  const span = Math.max(1, max - min);
  const pts = values.map((v, i) => {
    const x = values.length === 1 ? w / 2 : (i / (values.length - 1)) * w;
    const y = height - ((v - min) / span) * (height - 4) - 2;
    return `${x.toFixed(2)},${y.toFixed(2)}`;
  });
  return (
    <svg width="100%" height={height} viewBox={`0 0 ${w} ${height}`} preserveAspectRatio="none">
      {[0, 62, 82].map((g) => (
        <line key={g} x1="0" x2={w} y1={height - ((g - min) / span) * (height - 4) - 2} y2={height - ((g - min) / span) * (height - 4) - 2} stroke="var(--rule)" strokeWidth="0.5" strokeDasharray="1 2" />
      ))}
      <polyline points={pts.join(" ")} fill="none" stroke={tone} strokeWidth="1.4" vectorEffect="non-scaling-stroke" />
      {values.length > 0 && <circle cx={pts[pts.length - 1].split(",")[0]} cy={pts[pts.length - 1].split(",")[1]} r="1.6" fill={tone} />}
    </svg>
  );
}

/** Scrolling dark scope for live signal traces. */
export function Scope({
  label,
  value,
  series,
  height = 96,
  color = "#cfd8dd",
  fill = true,
  yLabel,
}: {
  label: string;
  value?: string;
  series: number[];
  height?: number;
  color?: string;
  fill?: boolean;
  yLabel?: string;
}) {
  const ref = useRef<HTMLCanvasElement | null>(null);
  const dataRef = useRef(series);
  dataRef.current = series;

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth;
    const h = height;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    ctx.strokeStyle = "rgba(120,140,155,0.16)";
    ctx.lineWidth = 1;
    for (let x = 0; x < w; x += 26) {
      ctx.beginPath();
      ctx.moveTo(x + 0.5, 0);
      ctx.lineTo(x + 0.5, h);
      ctx.stroke();
    }
    for (let y = 0; y < h; y += 24) {
      ctx.beginPath();
      ctx.moveTo(0, y + 0.5);
      ctx.lineTo(w, y + 0.5);
      ctx.stroke();
    }
    ctx.strokeStyle = "rgba(120,140,155,0.34)";
    ctx.beginPath();
    ctx.moveTo(0, h / 2 + 0.5);
    ctx.lineTo(w, h / 2 + 0.5);
    ctx.stroke();

    const data = dataRef.current;
    if (data.length > 1) {
      const step = w / Math.max(1, data.length - 1);
      ctx.beginPath();
      data.forEach((v, i) => {
        const y = h / 2 - Math.max(-1, Math.min(1, v)) * (h / 2 - 4);
        if (i === 0) ctx.moveTo(0, y);
        else ctx.lineTo(i * step, y);
      });
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.15;
      ctx.stroke();
      if (fill) {
        ctx.lineTo(w, h / 2);
        ctx.lineTo(0, h / 2);
        ctx.closePath();
        ctx.fillStyle = `${color}18`;
        ctx.fill();
      }
    }
  }, [series, height, color, fill]);

  return (
    <div className="scope">
      <canvas ref={ref} style={{ height }} />
      <span className="scope-label">{label}</span>
      {value && <span className="scope-val">{value}</span>}
      {yLabel && (
        <span className="scope-label" style={{ top: "auto", bottom: 5, color: "#4d5a66" }}>
          {yLabel}
        </span>
      )}
    </div>
  );
}

export function DimensionRow({
  label,
  value,
  weight,
  coverage,
  note,
}: {
  label: string;
  value: number | null;
  weight: number;
  coverage?: number;
  note?: string;
}) {
  const rounded = value === null ? null : Math.round(value);
  const tone = rounded === null ? "accent" : rounded >= 82 ? "green" : rounded >= 62 ? "amber" : "red";
  return (
    <div style={{ marginBottom: 12 }}>
      <div className="spread" style={{ marginBottom: 4 }}>
        <span style={{ fontSize: 12.5 }}>{label}</span>
        <span className="mono" style={{ fontSize: 11.5 }}>
          {value === null ? "no evidence" : `${num(value, 0)}/100`}
          <span className="dim2" style={{ marginLeft: 6 }}>{Math.round(weight * 100)}%</span>
        </span>
      </div>
      <Bar value={value ?? 0} tone={tone as "green" | "amber" | "red" | "accent"} />
      {(note || coverage !== undefined) && (
        <div className="small dim2" style={{ fontSize: 10.5, marginTop: 3 }}>
          {coverage !== undefined && coverage < 0.999 ? `evidence ${Math.round(coverage * 100)}% · ` : ""}
          {note}
        </div>
      )}
    </div>
  );
}
