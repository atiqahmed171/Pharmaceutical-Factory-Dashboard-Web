import React from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppCtx, FilterBar, useDashboard } from "../App";
import { api, qs, Rollup } from "../api";
import { Card, DataTable, ErrorBox, fmt, money, pct, SERIES, Spinner } from "../ui";

export default function Buildings() {
  const { project, filters, setFilters } = React.useContext(AppCtx);
  const { data, error, loading } = useDashboard();
  const [view, setView] = React.useState<"building" | "plot" | "division">("building");
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner />;
  const rows: Rollup[] = view === "building" ? data.by_building : view === "plot" ? data.by_plot : data.by_division;
  const shown = rows.filter((r) => r.selling || r.item_count);
  return (
    <div className={loading ? "loading-fade" : ""}>
      <div className="page-head"><h1>Plot, building &amp; division analysis</h1></div>
      <FilterBar options={data.options} />
      <div className="tabs">
        {(["building", "plot", "division"] as const).map((v) => (
          <button key={v} className={view === v ? "active" : ""} onClick={() => setView(v)}>By {v === "division" ? "BOQ division" : v}</button>
        ))}
      </div>
      <Card title={`Cost by ${view}`}>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={shown} margin={{ left: 8, right: 8 }} barCategoryGap={8}>
            <CartesianGrid vertical={false} stroke="#e5e9f0" />
            <XAxis dataKey={view} tick={{ fontSize: 10 }} interval={0} angle={view === "division" ? -25 : 0} textAnchor={view === "division" ? "end" : "middle"} height={view === "division" ? 90 : 30} />
            <YAxis tickFormatter={(v) => money(v)} tick={{ fontSize: 11 }} />
            <Tooltip formatter={(v: any) => fmt(Number(v))} labelFormatter={(b) => `${b} ${data.building_names[b] ?? ""}`} />
            <Legend />
            <Bar isAnimationActive={false} dataKey="direct_cost" name="Direct" stackId="a" fill={SERIES[0]} stroke="#fff" />
            <Bar isAnimationActive={false} dataKey="overhead" name="Overhead" stackId="a" fill={SERIES[1]} stroke="#fff" />
            <Bar isAnimationActive={false} dataKey="profit" name="Profit" stackId="a" fill={SERIES[2]} stroke="#fff" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
        <DataTable
          rows={shown}
          onRow={(r) => view !== "plot" && setFilters({ ...filters, [view]: r[view] === "Unassigned" ? undefined : r[view] })}
          cols={[
            { key: view, label: view === "division" ? "BOQ division" : view[0].toUpperCase() + view.slice(1), render: (r) => <>{r[view]} {view === "building" && <span className="muted">{data.building_names[r.building] ?? ""}</span>}</> },
            { key: "item_count", label: "BOQ lines", num: true, render: (r) => fmt(r.item_count) },
            { key: "direct_cost", label: "Direct", num: true, render: (r) => fmt(r.direct_cost) },
            { key: "overhead", label: "Overhead", num: true, render: (r) => fmt(r.overhead) },
            { key: "profit", label: "Profit", num: true, render: (r) => fmt(r.profit) },
            { key: "selling", label: "Selling", num: true, render: (r) => <b>{fmt(r.selling)}</b> },
            { key: "share_pct", label: "Share", num: true, render: (r) => pct(r.share_pct) },
            { key: "manhours", label: "Man-hours", num: true, render: (r) => fmt(r.manhours) },
          ]}
        />
        <p className="note">Click a row to filter the whole platform to it. “Unassigned” = cost the source documents do not allocate to a building or plot.</p>
      </Card>
      <ItemExplorer />
    </div>
  );
}

export function ItemExplorer() {
  const { project, filters } = React.useContext(AppCtx);
  const [q, setQ] = React.useState("");
  const [query, setQuery] = React.useState("");
  const [res, setRes] = React.useState<{ total: number; rows: any[] } | null>(null);
  React.useEffect(() => {
    api.get<{ total: number; rows: any[] }>(`/api/projects/${project.id}/items${qs({ ...filters, q: query, size: 1000 })}`).then(setRes);
  }, [project.id, JSON.stringify(filters), query]);
  return (
    <Card
      title={`Approved BOQ lines ${res ? `(${fmt(res.total)})` : ""}`}
      actions={
        <form onSubmit={(e) => { e.preventDefault(); setQuery(q); }} className="inline-form">
          <input placeholder="Search description, code, ref…" value={q} onChange={(e) => setQ(e.target.value)} />
          <button className="btn small">Search</button>
        </form>
      }
    >
      {!res ? <Spinner /> : (
        <DataTable
          pageSize={50}
          rows={res.rows}
          cols={[
            { key: "document", label: "Document", render: (r) => <a href={`#/documents/${r.document_id}`}>{r.document}</a> },
            { key: "source_ref", label: "Ref" },
            { key: "building", label: "Bldg" },
            { key: "discipline", label: "Discipline" },
            { key: "item_code", label: "Code" },
            { key: "description", label: "Description", width: 320, render: (r) => <span className="desc" title={r.description}>{r.description}</span> },
            { key: "unit", label: "Unit" },
            { key: "qty", label: "Qty", num: true },
            { key: "unit_rate", label: "Rate", num: true },
            { key: "amount", label: "Amount", num: true },
            { key: "direct_cost", label: "Direct", num: true },
          ]}
        />
      )}
      {res && res.total > res.rows.length && <p className="note">Showing the first {res.rows.length} by amount; use search or filters to narrow down.</p>}
    </Card>
  );
}
