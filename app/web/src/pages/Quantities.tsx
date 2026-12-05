import React from "react";
import { AppCtx, FilterBar, useDashboard } from "../App";
import { api, qs } from "../api";
import { Card, DataTable, ErrorBox, fmt, Kpi, money, pct, Spinner } from "../ui";

export default function Quantities() {
  const { project, filters, meta } = React.useContext(AppCtx);
  const dash = useDashboard();
  const [data, setData] = React.useState<any>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [kind, setKind] = React.useState<"all" | "add" | "omit">("all");
  React.useEffect(() => {
    api.get(`/api/projects/${project.id}/quantities${qs(filters)}`).then(setData, setErr);
  }, [project.id, JSON.stringify(filters)]);
  if (err) return <ErrorBox error={err} />;
  if (!data) return <Spinner />;
  const s = data.summary;
  const rows = data.rows.filter((r: any) => (kind === "add" ? r.qty_variance > 0 : kind === "omit" ? r.qty_variance < 0 : r.qty_variance !== 0));
  const cur = project.currency;
  return (
    <div>
      <div className="page-head"><h1>Quantity &amp; cost analysis</h1></div>
      <p className="muted">BOQ quantities against measured / adjusted quantities from approved documents (tender-adjustment sheets and measured take-offs). Unpriced measured lines are valued at the matching BOQ rate where one exists.</p>
      <FilterBar options={dash.data?.options} show={["building", "discipline", "division", "doc_type"]} />
      <div className="kpis">
        <Kpi label="Lines compared" value={fmt(s.compared)} sub={`${s.unchanged} unchanged · ${s.unpriced} without a rate`} />
        <Kpi label="Additional quantities" value={money(s.addition_value, cur)} sub={`${s.additions} lines`} tone="bad" />
        <Kpi label="Omitted quantities" value={money(s.omission_value, cur)} sub={`${s.omissions} lines`} tone="good" />
        <Kpi label="Net financial impact" value={money(s.net, cur)} sub={s.net < 0 ? "Saving against BOQ" : "Increase against BOQ"} tone={s.net < 0 ? "good" : "bad"} />
      </div>
      <BySource rows={data.rows} />
      <Card
        title="Quantity variances"
        actions={
          <div className="tabs inline">
            {(["all", "add", "omit"] as const).map((k) => <button key={k} className={kind === k ? "active" : ""} onClick={() => setKind(k)}>{k === "all" ? "All changes" : k === "add" ? "Additions" : "Omissions"}</button>)}
          </div>
        }
      >
        <DataTable
          pageSize={50}
          rows={rows}
          cols={[
            { key: "document", label: "Source", width: 170, render: (r) => <a href={`#/documents/${r.document_id}`} title={meta.doc_types[r.doc_type]} className="desc" style={{ maxWidth: 200 }}>{r.document}</a> },
            { key: "source_ref", label: "Ref" },
            { key: "building", label: "Bldg" },
            { key: "discipline", label: "Discipline" },
            { key: "description", label: "Description", width: 300, render: (r) => <span className="desc" title={r.description}>{r.description}</span> },
            { key: "unit", label: "Unit" },
            { key: "qty", label: "BOQ qty", num: true },
            { key: "actual_qty", label: "Actual qty", num: true },
            { key: "qty_variance", label: "Variance", num: true, render: (r) => <span className={r.qty_variance > 0 ? "bad" : "good"}>{fmt(r.qty_variance, 2)}</span> },
            { key: "qty_variance_pct", label: "%", num: true, render: (r) => pct(r.qty_variance_pct) },
            { key: "rate_used", label: "Rate", num: true, render: (r) => <span title={r.rate_source ?? ""}>{fmt(r.rate_used, 2)}{r.rate_source ? "*" : ""}</span> },
            { key: "cost_impact", label: "Cost impact", num: true, render: (r) => (r.cost_impact === null ? <span className="na">no rate</span> : <span className={r.cost_impact > 0 ? "bad" : "good"}>{fmt(r.cost_impact)}</span>) },
          ]}
        />
        <p className="note">* rate taken from the matching line of an approved priced BOQ. Filter by document type to avoid counting the same scope twice when both a tender adjustment and a measured take-off cover it.</p>
      </Card>
    </div>
  );
}

function BySource({ rows }: { rows: any[] }) {
  const { meta } = React.useContext(AppCtx);
  const g: Record<string, { n: number; add: number; omit: number }> = {};
  for (const r of rows) {
    const k = r.doc_type;
    g[k] = g[k] ?? { n: 0, add: 0, omit: 0 };
    g[k].n++;
    if ((r.cost_impact ?? 0) > 0) g[k].add += r.cost_impact;
    else g[k].omit += r.cost_impact ?? 0;
  }
  const keys = Object.keys(g);
  if (keys.length < 2) return null;
  return (
    <Card title="Impact by source type">
      <table className="table compact">
        <thead><tr><th>Source type</th><th className="num">Lines</th><th className="num">Additions</th><th className="num">Omissions</th><th className="num">Net</th></tr></thead>
        <tbody>{keys.map((k) => (
          <tr key={k}><td>{meta.doc_types[k] ?? k}</td><td className="num">{fmt(g[k].n)}</td><td className="num bad">{fmt(g[k].add)}</td><td className="num good">{fmt(g[k].omit)}</td><td className="num"><b>{fmt(g[k].add + g[k].omit)}</b></td></tr>
        ))}</tbody>
      </table>
      <p className="note warn">Tender adjustments and measured take-offs can cover the same scope (e.g. mechanical works). Use the document-type filter to read one source at a time instead of adding them.</p>
    </Card>
  );
}
