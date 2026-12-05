import React from "react";
import { AppCtx } from "../App";
import { api } from "../api";
import { Badge, Card, ErrorBox, fmt, Spinner } from "../ui";

const CAT: Record<string, string> = {
  cost_optimisation: "Cost optimisation", missing_item: "Missing BOQ items", rate_anomaly: "Unusual unit rates", scope_gap: "Scope gaps & exclusions",
  duplicate: "Duplicate items", quotation_comparison: "Quotation comparison", budget_overrun: "Budget overrun", discipline_risk: "Discipline cost risk",
  qualification: "Qualifications & assumptions", commercial_risk: "Commercial risk", programme_risk: "Programme risk",
};

export default function Insights() {
  const { project, can, meta } = React.useContext(AppCtx);
  const [data, setData] = React.useState<{ ai_available: boolean; rows: any[] } | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);
  const [runMsg, setRunMsg] = React.useState<string | null>(null);
  const [cat, setCat] = React.useState("");
  const [sev, setSev] = React.useState("");
  const [src, setSrc] = React.useState("");
  const [status, setStatus] = React.useState("open");
  const load = React.useCallback(() => api.get<any>(`/api/projects/${project.id}/insights`).then(setData, setErr), [project.id]);
  React.useEffect(() => { load(); }, [load]);
  const run = async () => {
    setBusy(true); setErr(null); setRunMsg(null);
    try {
      const r = await api.post<any>(`/api/projects/${project.id}/insights/run`);
      setRunMsg(`Analysis complete: ${r.rules} rule-based findings${r.ai_available ? `, ${r.ai} AI findings` : " (AI not configured)"}${r.ai_error ? `. AI error: ${r.ai_error}` : ""}.`);
      load();
    } catch (e) { setErr(e); } finally { setBusy(false); }
  };
  const setInsight = async (id: number, s: string) => {
    const u = await api.patch<any>(`/api/insights/${id}`, { status: s });
    setData((d) => d && { ...d, rows: d.rows.map((r) => (r.id === id ? u : r)) });
  };
  if (!data) return err ? <ErrorBox error={err} /> : <Spinner />;
  const order: Record<string, number> = { high: 0, medium: 1, low: 2, info: 3 };
  const rows = data.rows
    .filter((r) => (!cat || r.category === cat) && (!sev || r.severity === sev) && (!src || r.source === src) && (!status || r.status === status))
    .sort((a, b) => order[a.severity] - order[b.severity] || Math.abs(b.cost_impact ?? 0) - Math.abs(a.cost_impact ?? 0));
  const counts = data.rows.reduce<Record<string, number>>((a, r) => ((a[r.category] = (a[r.category] ?? 0) + 1), a), {});
  return (
    <div>
      <div className="page-head">
        <h1>AI insights &amp; estimation analysis</h1>
        {can("insights") && <button className="btn primary" disabled={busy} onClick={run}>{busy ? "Analysing… (AI review can take a minute)" : "Run analysis"}</button>}
      </div>
      <p className="muted">
        Findings are recommendations only. Each cites the document lines it relies on, and nothing here changes approved commercial values.
        {meta.ai_available ? " Rule-based checks plus a Claude review of the approved data." : " Rule-based checks only: set ANTHROPIC_API_KEY on the server to add the Claude review."}
      </p>
      {runMsg && <div className="ok-box">{runMsg}</div>}
      <ErrorBox error={err} />
      <div className="cat-chips">
        <button className={!cat ? "chip active" : "chip"} onClick={() => setCat("")}>All ({data.rows.length})</button>
        {Object.entries(CAT).filter(([k]) => counts[k]).map(([k, v]) => (
          <button key={k} className={cat === k ? "chip active" : "chip"} onClick={() => setCat(k)}>{v} ({counts[k]})</button>
        ))}
      </div>
      <div className="filterbar">
        <label><span>Severity</span><select value={sev} onChange={(e) => setSev(e.target.value)}><option value="">All</option>{["high", "medium", "low", "info"].map((s) => <option key={s}>{s}</option>)}</select></label>
        <label><span>Source</span><select value={src} onChange={(e) => setSrc(e.target.value)}><option value="">All</option><option value="rules">Rules</option><option value="ai">AI</option></select></label>
        <label><span>Status</span><select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All</option><option value="open">Open</option><option value="accepted">Accepted</option><option value="dismissed">Dismissed</option></select></label>
      </div>
      {rows.length === 0 && <Card><p className="muted">No findings{data.rows.length ? " match the filters" : " yet – run the analysis"}.</p></Card>}
      <div className="insights">
        {rows.map((r) => (
          <div key={r.id} className={`insight sev-${r.severity}`}>
            <div className="insight-head">
              <Badge text={r.severity} kind={`sev-${r.severity}`} />
              <span className="muted small">{CAT[r.category] ?? r.category} · {r.source === "ai" ? "Claude AI" : "Rule check"}{r.discipline ? ` · ${r.discipline}` : ""}</span>
              {r.cost_impact !== null && <span className={`impact ${r.cost_impact > 0 ? "bad" : "good"}`}>Impact {fmt(r.cost_impact)} {project.currency}</span>}
            </div>
            <h4>{r.title}</h4>
            <p>{r.detail}</p>
            {r.recommendation && <p className="rec"><b>Recommended action:</b> {r.recommendation}</p>}
            {r.references?.length > 0 && (
              <details>
                <summary>Evidence ({r.references.length} reference{r.references.length > 1 ? "s" : ""})</summary>
                <ul className="refs">{r.references.map((x: any, i: number) => <li key={i}><a href={`#/documents/${x.document_id}`}>{x.text}</a></li>)}</ul>
              </details>
            )}
            {can("approve") && (
              <div className="btn-row">
                {r.status !== "accepted" && <button className="btn small" onClick={() => setInsight(r.id, "accepted")}>Accept for action</button>}
                {r.status !== "dismissed" && <button className="btn small ghost" onClick={() => setInsight(r.id, "dismissed")}>Dismiss</button>}
                {r.status !== "open" && <button className="btn small ghost" onClick={() => setInsight(r.id, "open")}>Re-open</button>}
                <Badge text={r.status} />
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
