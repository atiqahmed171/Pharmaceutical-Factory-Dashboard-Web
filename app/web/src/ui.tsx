import React from "react";

export const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
export const OTHER = "#9aa5b1";
// fixed colour per discipline (identity follows the entity, never its rank)
export const DISC_COLOR: Record<string, string> = {
  "Mechanical / HVAC": SERIES[0],
  "Plumbing & Drainage": SERIES[1],
  Firefighting: SERIES[2],
  Electrical: SERIES[3],
  ELV: SERIES[4],
  "Civil & Structural": SERIES[5],
  Architectural: SERIES[6],
  "External Works": SERIES[7],
  "Other Disciplines": OTHER,
};

export function fmt(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });
}
export function money(v: number | null | undefined, cur = ""): string {
  if (v === null || v === undefined) return "—";
  const a = Math.abs(v);
  const s = a >= 1e6 ? `${(v / 1e6).toFixed(2)}M` : a >= 1e3 ? `${(v / 1e3).toFixed(1)}K` : v.toFixed(0);
  return cur ? `${cur} ${s}` : s;
}
export function pct(v: number | null | undefined, d = 1): string {
  return v === null || v === undefined ? "—" : `${v.toFixed(d)}%`;
}
export function dateStr(v: string | null | undefined): string {
  if (!v) return "—";
  return v.slice(0, 16).replace("T", " ");
}

export function Kpi(props: { label: string; value: string; sub?: React.ReactNode; tone?: "good" | "bad" | "warn" | "na" }) {
  return (
    <div className={`kpi ${props.tone ?? ""}`}>
      <div className="kpi-label">{props.label}</div>
      <div className="kpi-value">{props.value}</div>
      {props.sub && <div className="kpi-sub">{props.sub}</div>}
    </div>
  );
}

export function Card(props: { title?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={`card ${props.className ?? ""}`}>
      {(props.title || props.actions) && (
        <header className="card-head">
          <h3>{props.title}</h3>
          <div className="card-actions">{props.actions}</div>
        </header>
      )}
      <div className="card-body">{props.children}</div>
    </section>
  );
}

export function Badge({ text, kind }: { text: string; kind?: string }) {
  return <span className={`badge badge-${kind ?? text}`}>{text.replace(/_/g, " ")}</span>;
}

export function Spinner() {
  return <div className="spinner" aria-label="Loading" />;
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  return <div className="error-box">{error instanceof Error ? error.message : String(error)}</div>;
}

export function Flags({ flags }: { flags: string[] }) {
  if (!flags.length) return null;
  return (
    <div className="flags">
      <strong>⚠ Data flagged for review</strong>
      <ul>
        {flags.map((f, i) => (
          <li key={i}>{f}</li>
        ))}
      </ul>
    </div>
  );
}

type Col<T> = { key: string; label: string; render?: (r: T) => React.ReactNode; num?: boolean; sortValue?: (r: T) => any; width?: number };

export function DataTable<T extends Record<string, any>>(props: {
  rows: T[];
  cols: Col<T>[];
  footer?: React.ReactNode;
  onRow?: (r: T) => void;
  rowClass?: (r: T) => string;
  pageSize?: number;
  empty?: string;
}) {
  const [sort, setSort] = React.useState<{ key: string; desc: boolean } | null>(null);
  const [page, setPage] = React.useState(0);
  const size = props.pageSize ?? 1000;
  let rows = props.rows;
  if (sort) {
    const col = props.cols.find((c) => c.key === sort.key);
    const val = (r: T) => (col?.sortValue ? col.sortValue(r) : r[sort.key]);
    rows = [...rows].sort((a, b) => {
      const x = val(a), y = val(b);
      if (x === y) return 0;
      if (x === null || x === undefined) return 1;
      if (y === null || y === undefined) return -1;
      return (x < y ? -1 : 1) * (sort.desc ? -1 : 1);
    });
  }
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const shown = rows.slice(page * size, page * size + size);
  React.useEffect(() => setPage(0), [props.rows]);
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            {props.cols.map((c) => (
              <th
                key={c.key}
                className={c.num ? "num" : ""}
                style={c.width ? { minWidth: c.width } : undefined}
                onClick={() => setSort((s) => ({ key: c.key, desc: s?.key === c.key ? !s.desc : true }))}
              >
                {c.label}
                {sort?.key === c.key ? (sort.desc ? " ▾" : " ▴") : ""}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.length === 0 && (
            <tr>
              <td colSpan={props.cols.length} className="muted center">
                {props.empty ?? "No data"}
              </td>
            </tr>
          )}
          {shown.map((r, i) => (
            <tr key={(r.id as any) ?? i} onClick={props.onRow ? () => props.onRow!(r) : undefined} className={`${props.onRow ? "clickable" : ""} ${props.rowClass?.(r) ?? ""}`}>
              {props.cols.map((c) => (
                <td key={c.key} className={c.num ? "num" : ""}>
                  {c.render ? c.render(r) : c.num ? fmt(r[c.key], 2) : (r[c.key] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
        {props.footer && <tfoot>{props.footer}</tfoot>}
      </table>
      {pages > 1 && (
        <div className="pager">
          <button disabled={page === 0} onClick={() => setPage(page - 1)}>‹ Prev</button>
          <span>
            Page {page + 1} of {pages} · {rows.length} rows
          </span>
          <button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next ›</button>
        </div>
      )}
    </div>
  );
}

export function useAsync<T>(fn: () => Promise<T>, deps: React.DependencyList): { data: T | null; error: unknown; loading: boolean; reload: () => void } {
  const [state, setState] = React.useState<{ data: T | null; error: unknown; loading: boolean }>({ data: null, error: null, loading: true });
  const [tick, setTick] = React.useState(0);
  React.useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true }));
    fn().then(
      (data) => live && setState({ data, error: null, loading: false }),
      (error) => live && setState({ data: null, error, loading: false }),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { ...state, reload: () => setTick((t) => t + 1) };
}
