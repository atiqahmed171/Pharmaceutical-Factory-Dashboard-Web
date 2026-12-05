import React from "react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppCtx, FilterBar, useDashboard } from "../App";
import { Card, DISC_COLOR, ErrorBox, Flags, fmt, Kpi, money, OTHER, pct, SERIES, Spinner } from "../ui";

const tickMoney = (v: number) => money(v);
const tipMoney = (v: any) => fmt(Number(v), 0);

export default function Overview() {
  const { project, go } = React.useContext(AppCtx);
  const { data, error, loading } = useDashboard();
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner />;
  const k = data.kpis;
  const cur = project.currency;
  const disc = data.by_discipline.filter((d) => d.selling || d.direct_cost);
  const bldg = data.by_building.filter((d) => d.selling);
  const variance = k.duration_variance_days;
  const cats = Object.entries(data.category_totals).filter(([, v]) => v !== null) as [string, number][];
  return (
    <div className={loading ? "loading-fade" : ""}>
      <div className="page-head">
        <div>
          <h1>{project.name}</h1>
          <div className="muted">
            {project.client} · {project.location} · Figures from approved, current document revisions ({k.approved_documents} documents)
          </div>
        </div>
        <img className="head-logo" src={`/api/projects/${project.id}/logo`} alt="" onError={(e) => ((e.target as HTMLImageElement).style.display = "none")} />
      </div>
      <FilterBar options={data.options} />
      <div className="kpis">
        <Kpi label="Total direct cost" value={money(k.direct_cost, cur)} sub={fmt(k.direct_cost)} />
        <Kpi label="Total selling price" value={money(k.selling, cur)} sub={fmt(k.selling)} />
        <Kpi label="Total overhead" value={money(k.overhead, cur)} sub={`${pct(k.overhead_pct)} of direct cost`} />
        <Kpi label="Total profit" value={money(k.profit, cur)} sub={`Markup ${pct(k.markup_pct)} on direct`} />
        <Kpi label="Profit margin" value={pct(k.profit_margin_pct)} sub="Profit ÷ selling × 100" />
        <Kpi label="Estimated man-hours" value={fmt(k.manhours)} sub="Sum of discipline man-hours" tone={k.manhours ? undefined : "na"} />
        <Kpi
          label="Project duration"
          value={k.contractual_days ? `${k.contractual_days} days` : "—"}
          sub={
            <>
              Estimated {k.estimated_days ? `${fmt(k.estimated_days)} days` : "n/a"} ·{" "}
              <b className={variance > 0 ? "bad" : variance < 0 ? "warn" : ""}>
                {variance === null || variance === undefined ? "variance n/a" : `${variance > 0 ? "+" : ""}${fmt(variance)} days`}
              </b>
            </>
          }
          tone={variance > 0 ? "bad" : variance < 0 ? "warn" : undefined}
        />
        <Kpi label="Documents uploaded" value={fmt(k.documents)} sub={<a href="#/documents">{k.approved_documents} approved</a>} />
        <Kpi label="Pending reviews" value={fmt(k.pending_reviews)} sub={<a href="#/documents">Open review queue</a>} tone={k.pending_reviews ? "warn" : "good"} />
        <Kpi label="Completion status" value={k.completion_pct === null ? "Not reported" : pct(k.completion_pct, 0)} sub={k.completion_pct === null ? "No progress data – for review" : "Reported progress"} tone={k.completion_pct === null ? "na" : undefined} />
      </div>

      <div className="grid-2">
        <Card title="Cost build-up by discipline" actions={<button className="link" onClick={() => go("disciplines")}>Details →</button>}>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={disc} layout="vertical" margin={{ left: 8, right: 16 }} barCategoryGap={6}>
              <CartesianGrid horizontal={false} stroke="#e5e9f0" />
              <XAxis type="number" tickFormatter={tickMoney} tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="discipline" width={130} tick={{ fontSize: 11 }} />
              <Tooltip formatter={tipMoney} />
              <Legend />
              <Bar isAnimationActive={false} dataKey="direct_cost" name="Direct cost" stackId="a" fill={SERIES[0]} stroke="#fff" strokeWidth={1} />
              <Bar isAnimationActive={false} dataKey="overhead" name="Overhead" stackId="a" fill={SERIES[1]} stroke="#fff" strokeWidth={1} />
              <Bar isAnimationActive={false} dataKey="profit" name="Profit" stackId="a" fill={SERIES[2]} stroke="#fff" strokeWidth={1} radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>
        <Card title="Share of selling price">
          <ResponsiveContainer width="100%" height={320}>
            <PieChart>
              <Pie data={disc} dataKey="selling" nameKey="discipline" innerRadius={70} outerRadius={115} paddingAngle={1} stroke="#fff" strokeWidth={2}
                label={(e: any) => (e.percent > 0.04 ? `${(e.percent * 100).toFixed(0)}%` : "")} labelLine={false}>
                {disc.map((d) => (
                  <Cell key={d.discipline} fill={DISC_COLOR[d.discipline] ?? OTHER} />
                ))}
              </Pie>
              <Tooltip formatter={tipMoney} />
              <Legend layout="vertical" align="right" verticalAlign="middle" wrapperStyle={{ fontSize: 12 }} />
            </PieChart>
          </ResponsiveContainer>
        </Card>
      </div>

      <div className="grid-2">
        <Card title="Selling price by building / area" actions={<button className="link" onClick={() => go("buildings")}>Details →</button>}>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={bldg} margin={{ left: 8, right: 8 }}>
              <CartesianGrid vertical={false} stroke="#e5e9f0" />
              <XAxis dataKey="building" tick={{ fontSize: 11 }} />
              <YAxis tickFormatter={tickMoney} tick={{ fontSize: 11 }} />
              <Tooltip formatter={tipMoney} labelFormatter={(b) => `${b} ${data.building_names[b] ?? ""}`} />
              <Bar isAnimationActive={false} dataKey="selling" name="Selling price" fill={SERIES[0]} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <p className="note">“Unassigned” holds project-wide divisions (e.g. concrete, finishes) that the source prices for all buildings together.</p>
        </Card>
        <Card title="Cost by category (direct-cost components, overhead, profit)">
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={cats.map(([c, v]) => ({ c: c[0].toUpperCase() + c.slice(1), v }))} margin={{ left: 8, right: 8 }}>
              <CartesianGrid vertical={false} stroke="#e5e9f0" />
              <XAxis dataKey="c" tick={{ fontSize: 11 }} />
              <YAxis tickFormatter={tickMoney} tick={{ fontSize: 11 }} />
              <Tooltip formatter={tipMoney} />
              <Bar isAnimationActive={false} dataKey="v" name="Amount" fill={SERIES[0]} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>

      <div className="grid-2">
        <Card title="Programme: contractual vs estimated duration" actions={<button className="link" onClick={() => go("programme")}>Programme →</button>}>
          <DurationBars contractual={k.contractual_days} estimated={k.estimated_days} />
          <p className="note">
            Contractual: {data.programme.contractual_source ?? "n/a"}
            {data.programme.contractual_verified ? " (verified)" : " – not yet verified against a contract document"}. Estimated: {data.programme.estimated_source ?? "n/a"}.
          </p>
        </Card>
        <Card title="Summary by discipline">
          <table className="table compact">
            <thead>
              <tr><th>Discipline</th><th className="num">Direct</th><th className="num">Selling</th><th className="num">Margin</th><th className="num">Man-hours</th></tr>
            </thead>
            <tbody>
              {data.by_discipline.map((d) => (
                <tr key={d.discipline}>
                  <td><span className="swatch" style={{ background: DISC_COLOR[d.discipline] ?? OTHER }} />{d.discipline}</td>
                  <td className="num">{fmt(d.direct_cost)}</td>
                  <td className="num">{fmt(d.selling)}</td>
                  <td className="num">{pct(d.profit_margin_pct)}</td>
                  <td className="num">{d.manhours === null ? <span className="na">n/a</span> : fmt(d.manhours)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr><td>Total</td><td className="num">{fmt(k.direct_cost)}</td><td className="num">{fmt(k.selling)}</td><td className="num">{pct(k.profit_margin_pct)}</td><td className="num">{fmt(k.manhours)}</td></tr>
            </tfoot>
          </table>
        </Card>
      </div>
      <Flags flags={data.flags} />
    </div>
  );
}

export function DurationBars({ contractual, estimated }: { contractual: number | null; estimated: number | null }) {
  const max = Math.max(contractual ?? 0, estimated ?? 0, 1);
  const row = (label: string, v: number | null, color: string) => (
    <div className="dur-row">
      <span className="dur-label">{label}</span>
      <div className="dur-track">
        {v !== null && <div className="dur-bar" style={{ width: `${(v / max) * 100}%`, background: color }} />}
      </div>
      <span className="dur-val">{v === null ? "n/a" : `${fmt(v)} days`}</span>
    </div>
  );
  const variance = contractual !== null && estimated !== null ? estimated - contractual : null;
  return (
    <div className="dur">
      {row("Contractual", contractual, SERIES[0])}
      {row("Estimated required", estimated, SERIES[1])}
      <div className={`dur-var ${variance !== null && variance > 0 ? "bad" : variance !== null && variance < 0 ? "warn" : ""}`}>
        Variance (estimated − contractual):{" "}
        <b>{variance === null ? "n/a – data unavailable" : `${variance > 0 ? "+" : ""}${fmt(variance)} days`}</b>
        {variance !== null && variance > 0 && " · programme delay risk"}
        {variance !== null && variance < 0 && " · priced duration shorter than contract: check time-related costs"}
      </div>
    </div>
  );
}
