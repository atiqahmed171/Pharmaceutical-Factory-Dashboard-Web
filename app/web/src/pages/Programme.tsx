import React from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppCtx, useDashboard } from "../App";
import { api } from "../api";
import { Card, ErrorBox, fmt, Kpi, SERIES, Spinner } from "../ui";
import { DurationBars } from "./Overview";

export default function Programme() {
  const { project, can, reloadProject } = React.useContext(AppCtx);
  const { data, error } = useDashboard();
  const [tick, setTick] = React.useState(0);
  const [err, setErr] = React.useState<unknown>(null);
  const [form, setForm] = React.useState<any>({});
  const [ms, setMs] = React.useState<any>({ name: "", planned_date: "", actual_date: "", critical: false, discipline: "" });
  React.useEffect(() => setForm({
    planned_start: project.planned_start ?? "", planned_finish: project.planned_finish ?? "", actual_start: project.actual_start ?? "",
    actual_finish: project.actual_finish ?? "", completion_pct: project.completion_pct ?? "", hours_per_day: project.hours_per_day ?? "",
    estimated_days: project.estimated_days ?? "", estimated_days_source: project.estimated_days_source ?? "",
  }), [project]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner />;
  const p = data.programme;
  const save = async () => {
    setErr(null);
    const body: any = {};
    for (const [k, v] of Object.entries(form)) body[k] = v === "" ? null : ["completion_pct", "hours_per_day", "estimated_days"].includes(k) ? Number(v) : v;
    try { await api.patch(`/api/projects/${project.id}`, body); reloadProject(); setTick(tick + 1); } catch (e) { setErr(e); }
  };
  const addMs = async () => {
    try {
      await api.post(`/api/projects/${project.id}/milestones`, { ...ms, planned_date: ms.planned_date || null, actual_date: ms.actual_date || null, discipline: ms.discipline || null });
      setMs({ name: "", planned_date: "", actual_date: "", critical: false, discipline: "" });
      reloadProject();
    } catch (e) { setErr(e); }
  };
  const delMs = async (id: number) => { await api.del(`/api/milestones/${id}`); reloadProject(); };
  const field = (k: string, label: string, type = "text") => (
    <label>{label}<input type={type} value={form[k] ?? ""} onChange={(e) => setForm({ ...form, [k]: e.target.value })} disabled={!can("programme")} /></label>
  );
  return (
    <div>
      <div className="page-head"><h1>Project programme analysis</h1></div>
      <div className="kpis">
        <Kpi label="Contractual duration" value={p.contractual_days ? `${p.contractual_days} days` : "—"} sub={p.contractual_verified ? "Verified from contract document" : "Initial value – subject to document verification"} tone={p.contractual_verified ? "good" : "warn"} />
        <Kpi label="Estimated required duration" value={p.estimated_days ? `${fmt(p.estimated_days)} days` : "n/a"} sub={p.estimated_source ?? "No approved document states it"} tone={p.estimated_days ? undefined : "na"} />
        <Kpi label="Schedule variance" value={p.variance_days === null ? "n/a" : `${p.variance_days > 0 ? "+" : ""}${fmt(p.variance_days)} days`} sub="Estimated required − contractual" tone={p.variance_days > 0 ? "bad" : p.variance_days < 0 ? "warn" : undefined} />
        <Kpi label="Completion" value={p.completion_pct === null ? "Not reported" : `${fmt(p.completion_pct)}%`} tone={p.completion_pct === null ? "na" : undefined} />
      </div>
      <div className="grid-2">
        <Card title="Contractual vs estimated"><DurationBars contractual={p.contractual_days} estimated={p.estimated_days} /></Card>
        <Card title="Dates & progress" actions={can("programme") && <button className="btn small primary" onClick={save}>Save</button>}>
          <ErrorBox error={err} />
          <div className="form-grid">
            {field("planned_start", "Planned start", "date")}{field("planned_finish", "Planned finish", "date")}
            {field("actual_start", "Actual start", "date")}{field("actual_finish", "Actual finish", "date")}
            {field("completion_pct", "Completion %", "number")}{field("hours_per_day", "Working hours per day (for manpower)", "number")}
            {field("estimated_days", "Estimated required days", "number")}{field("estimated_days_source", "Source of estimate")}
          </div>
          <p className="note">The contractual duration is changed in Project settings (reviewers/admins) or by approving a contract document that states it.</p>
        </Card>
      </div>
      <Card title="Critical milestones">
        <table className="table">
          <thead><tr><th>Milestone</th><th>Discipline</th><th>Planned</th><th>Actual</th><th className="num">Variance (days)</th><th>Critical</th><th>Source</th><th /></tr></thead>
          <tbody>
            {p.milestones.length === 0 && <tr><td colSpan={8} className="muted center">No milestones yet. They are added when an approved programme or contract lists them, or manually below.</td></tr>}
            {p.milestones.map((m: any) => (
              <tr key={m.id} className={m.critical ? "hl" : ""}>
                <td>{m.name}</td><td>{m.discipline ?? "—"}</td><td>{m.planned_date ?? "—"}</td><td>{m.actual_date ?? "—"}</td>
                <td className={`num ${m.variance_days > 0 ? "bad" : ""}`}>{m.variance_days ?? "—"}</td><td>{m.critical ? "●" : ""}</td>
                <td className="muted small">{m.source_ref ?? "manual"}</td>
                <td>{can("programme") && <button className="link danger" onClick={() => delMs(m.id)}>✕</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {can("programme") && (
          <div className="inline-form">
            <input placeholder="Milestone name" value={ms.name} onChange={(e) => setMs({ ...ms, name: e.target.value })} />
            <input type="date" value={ms.planned_date} onChange={(e) => setMs({ ...ms, planned_date: e.target.value })} title="Planned" />
            <input type="date" value={ms.actual_date} onChange={(e) => setMs({ ...ms, actual_date: e.target.value })} title="Actual" />
            <label className="check"><input type="checkbox" checked={ms.critical} onChange={(e) => setMs({ ...ms, critical: e.target.checked })} /> critical</label>
            <button className="btn small" disabled={!ms.name} onClick={addMs}>Add milestone</button>
          </div>
        )}
      </Card>
      <Card title="Discipline-wise manpower requirement">
        <div className="grid-2">
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={p.manpower.filter((m: any) => m.manhours)} layout="vertical" margin={{ left: 8, right: 16 }}>
              <CartesianGrid horizontal={false} stroke="#e5e9f0" />
              <XAxis type="number" tickFormatter={(v) => fmt(v)} tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="discipline" width={130} tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v: any) => fmt(Number(v))} />
              <Bar isAnimationActive={false} dataKey="manhours" name="Man-hours" fill={SERIES[0]} radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <table className="table compact">
            <thead><tr><th>Discipline</th><th className="num">Man-hours</th><th className="num">Avg. headcount</th></tr></thead>
            <tbody>{p.manpower.map((m: any) => (
              <tr key={m.discipline}><td>{m.discipline}</td><td className="num">{m.manhours === null ? <span className="na">n/a</span> : fmt(m.manhours)}</td><td className="num">{m.avg_headcount === null ? "—" : fmt(m.avg_headcount, 1)}</td></tr>
            ))}</tbody>
          </table>
        </div>
        <p className="note">Average headcount = man-hours ÷ (estimated required days × working hours per day). It shows once both are set.</p>
      </Card>
    </div>
  );
}
