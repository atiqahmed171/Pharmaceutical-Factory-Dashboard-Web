import { useMemo, useState, type CSSProperties, type ReactNode } from 'react';
import { discColor, fmt } from './calc';

export const UNAVAILABLE = 'Data unavailable – for review';

export function Unavailable({ note }: { note?: string }) {
  return (
    <span className="unavail" title={note}>
      ⚠ {UNAVAILABLE}
    </span>
  );
}

export function Money({ v, digits = 0, signed = false }: { v: number | null | undefined; digits?: number; signed?: boolean }) {
  if (v == null) return <Unavailable />;
  const cls = signed ? (v < 0 ? 'neg' : v > 0 ? 'pos' : '') : '';
  return (
    <span className={`num ${cls}`}>
      {signed && v > 0 ? '+' : ''}
      {fmt(v, digits)}
    </span>
  );
}

export function Kpi({
  label,
  value,
  sub,
  tone,
  unavailable,
  color,
}: {
  color?: string;
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  tone?: 'good' | 'warning' | 'critical' | 'neutral';
  unavailable?: boolean;
}) {
  return (
    <div className={`kpi ${tone ?? 'neutral'}`} style={color ? { borderLeftColor: color } : undefined}>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{unavailable ? <Unavailable /> : value}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </div>
  );
}

export function Card({ title, subtitle, children, actions, className, style }: { title?: ReactNode; subtitle?: ReactNode; children: ReactNode; actions?: ReactNode; className?: string; style?: CSSProperties }) {
  return (
    <section className={`card ${className ?? ''}`} style={style}>
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h3>{title}</h3>}
            {subtitle && <p className="muted">{subtitle}</p>}
          </div>
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

const BADGE: Record<string, string> = {
  Critical: 'critical', High: 'serious', Medium: 'warning', Low: 'good',
  Compliant: 'good', Deviation: 'critical', 'Partial - alternative proposed': 'warning', 'No specified list': 'neutral',
  Commercial: 'neutral', Technical: 'neutral', Contractual: 'neutral', Unknown: 'neutral',
  high: 'critical', review: 'warning',
};
const ICON: Record<string, string> = { critical: '⛔', serious: '▲', warning: '●', good: '✓', neutral: '' };

export function Badge({ text }: { text: string }) {
  const tone = BADGE[text] ?? 'neutral';
  return (
    <span className={`badge ${tone}`}>
      {ICON[tone] && <span aria-hidden>{ICON[tone]} </span>}
      {text}
    </span>
  );
}

export interface Column<T> {
  key: string;
  label: string;
  render?: (r: T) => ReactNode;
  value?: (r: T) => string | number | null | undefined;
  align?: 'right' | 'left';
  width?: string;
}

export function DataTable<T>({ rows, columns, pageSize = 25, search = true, empty = 'No rows for the current filters.' }: { rows: T[]; columns: Column<T>[]; pageSize?: number; search?: boolean; empty?: string }) {
  const [q, setQ] = useState('');
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [page, setPage] = useState(0);
  const filtered = useMemo(() => {
    let r = rows;
    if (q) {
      const ql = q.toLowerCase();
      r = r.filter((row) => columns.some((c) => String(c.value ? c.value(row) ?? '' : '').toLowerCase().includes(ql)));
    }
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      if (col?.value) {
        r = [...r].sort((a, b) => {
          const va = col.value!(a), vb = col.value!(b);
          if (va == null) return 1;
          if (vb == null) return -1;
          return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir;
        });
      }
    }
    return r;
  }, [rows, q, sort, columns]);
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const p = Math.min(page, pages - 1);
  const shown = filtered.slice(p * pageSize, (p + 1) * pageSize);
  return (
    <div className="table-wrap">
      {search && (
        <div className="table-tools">
          <input placeholder="Search…" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />
          <span className="muted">{filtered.length.toLocaleString()} rows</span>
        </div>
      )}
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              {columns.map((c) => (
                <th
                  key={c.key}
                  style={{ textAlign: c.align ?? 'left', width: c.width }}
                  onClick={() => c.value && setSort((s) => ({ key: c.key, dir: s?.key === c.key && s.dir === -1 ? 1 : -1 }))}
                  className={c.value ? 'sortable' : ''}
                >
                  {c.label}
                  {sort?.key === c.key ? (sort.dir === -1 ? ' ▼' : ' ▲') : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((r, i) => (
              <tr key={i}>
                {columns.map((c) => (
                  <td key={c.key} style={{ textAlign: c.align ?? 'left' }}>
                    {c.render ? c.render(r) : String(c.value?.(r) ?? '')}
                  </td>
                ))}
              </tr>
            ))}
            {!shown.length && (
              <tr>
                <td colSpan={columns.length} className="muted">{empty}</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="pager">
          <button disabled={p === 0} onClick={() => setPage(p - 1)}>‹ Prev</button>
          <span>Page {p + 1} of {pages}</span>
          <button disabled={p >= pages - 1} onClick={() => setPage(p + 1)}>Next ›</button>
        </div>
      )}
    </div>
  );
}

export function ChartTooltip({ active, payload, label, unit = 'SAR' }: { active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string; unit?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tip">
      <div className="tip-title">{label}</div>
      {payload.map((p) => (
        <div key={p.name} className="tip-row">
          <span className="swatch" style={{ background: p.color }} />
          <span>{p.name}</span>
          <b>{unit === 'SAR' ? `SAR ${fmt(p.value)}` : `${fmt(p.value)} ${unit}`}</b>
        </div>
      ))}
    </div>
  );
}

export const sarAxis = (v: number) => (Math.abs(v) >= 1e6 ? `${(v / 1e6).toFixed(0)}M` : Math.abs(v) >= 1e3 ? `${(v / 1e3).toFixed(0)}k` : `${v}`);

export function DiscChip({ name, sub }: { name: string; sub?: ReactNode }) {
  return (
    <span className="disc-chip">
      <i className="swatch" style={{ background: discColor(name) }} />
      <span>{name}{sub && <div className="muted">{sub}</div>}</span>
    </span>
  );
}

export function DiscLegend({ names }: { names: string[] }) {
  return <div className="legend">{names.map((n) => <span key={n}><i className="swatch" style={{ background: discColor(n) }} />{n}</span>)}</div>;
}

/** Y-axis tick for category axes that list disciplines: a colour swatch before the name. */
export function DiscTick(props: unknown) {
  const { x, y, payload } = props as { x: number; y: number; payload: { value: string } };
  return (
    <g transform={`translate(${x},${y})`}>
      <text x={-18} y={0} dy={4} textAnchor="end" fontSize={12} fill="#444">{payload.value}</text>
      <rect x={-14} y={-5} width={10} height={10} rx={2} fill={discColor(payload.value)} />
    </g>
  );
}
