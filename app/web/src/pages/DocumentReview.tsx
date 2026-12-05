import React from "react";
import { AppCtx } from "../App";
import { api, qs } from "../api";
import { Badge, Card, dateStr, ErrorBox, fmt, pct, Spinner } from "../ui";

type Doc = Record<string, any>;
const ITEM_COLS: { key: string; label: string; num?: boolean; w?: number }[] = [
  { key: "source_ref", label: "Ref", w: 90 },
  { key: "building", label: "Bldg", w: 60 },
  { key: "plot", label: "Plot", w: 50 },
  { key: "discipline", label: "Discipline", w: 130 },
  { key: "division", label: "Division", w: 120 },
  { key: "item_code", label: "Code", w: 60 },
  { key: "description", label: "Description", w: 320 },
  { key: "unit", label: "Unit", w: 50 },
  { key: "qty", label: "Qty", num: true },
  { key: "unit_rate", label: "Rate", num: true },
  { key: "amount", label: "Amount", num: true },
  { key: "actual_qty", label: "Actual qty", num: true },
  { key: "direct_cost", label: "Direct", num: true },
  { key: "material", label: "Material", num: true },
  { key: "labour", label: "Labour", num: true },
  { key: "manhours", label: "Man-hrs", num: true },
  { key: "supplier", label: "Supplier", w: 100 },
];
const LINE_COLS = ["label", "building", "discipline", "material", "labour", "equipment", "subcontract", "direct_cost", "overhead", "profit", "selling", "manhours"];
const NUMS = new Set(["qty", "unit_rate", "amount", "actual_qty", "direct_cost", "material", "labour", "equipment", "subcontract", "overhead", "profit", "selling", "manhours"]);

export default function DocumentReview({ id }: { id: number }) {
  const { meta, can, go, user } = React.useContext(AppCtx);
  const [doc, setDoc] = React.useState<Doc | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [tab, setTab] = React.useState("lines");
  const load = React.useCallback(() => api.get<Doc>(`/api/documents/${id}`).then(setDoc, setErr), [id]);
  React.useEffect(() => { load(); }, [load]);
  React.useEffect(() => {
    if (doc && ["uploaded", "processing"].includes(doc.status)) {
      const t = setTimeout(load, 2500);
      return () => clearTimeout(t);
    }
  }, [doc, load]);
  if (err) return <ErrorBox error={err} />;
  if (!doc) return <Spinner />;
  const pending = doc.status === "pending_review";
  const locked = ["approved", "superseded"].includes(doc.status);
  const editable = (pending && can("edit_extraction")) || (locked && can("override"));
  const ex = doc.extracted || {};
  return (
    <div>
      <div className="page-head">
        <div>
          <a href="#/documents" className="muted small">← Documents</a>
          <h1>{doc.title} <span className="muted">R{doc.revision_no}</span></h1>
          <div className="muted">{doc.filename} · {(doc.size / 1024).toFixed(0)} KB · uploaded {dateStr(doc.uploaded_at)} by {doc.uploaded_by_name ?? "system"} · <a href={`/api/documents/${doc.id}/file`}>Download original</a></div>
        </div>
        <Badge text={doc.status} />
      </div>
      {["uploaded", "processing"].includes(doc.status) && <div className="ok-box"><Spinner /> Extracting data… this page refreshes automatically.</div>}
      {doc.status === "failed" && <div className="error-box">Extraction failed: {doc.error}</div>}
      {locked && <div className="lock-box">🔒 This revision is {doc.status}. Its records are locked{can("override") ? "; as admin you can make an authorised correction with a reason (logged)." : "."}</div>}

      <div className="grid-3">
        <Card title="Recognition">
          <dl className="dl">
            <dt>Document type</dt>
            <dd>
              {pending && can("edit_extraction") ? (
                <select value={doc.doc_type} onChange={async (e) => setDoc(await api.patch(`/api/documents/${doc.id}`, { doc_type: e.target.value }))}>
                  {Object.entries(meta.doc_types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              ) : doc.doc_type_label}
              <div className="muted small">identified by {doc.doc_type_source ?? "—"}{doc.doc_type_confidence ? ` (${Math.round(doc.doc_type_confidence * 100)}% confidence)` : ""}</div>
            </dd>
            <dt>Method</dt><dd>{doc.extraction_method ?? "—"}</dd>
            <dt>Lines / cost lines</dt><dd>{fmt(doc.item_count)} / {fmt(doc.cost_line_count)}</dd>
            <dt>Totals of lines</dt><dd>Amount {fmt(doc.totals?.amount, 2)} · Direct {fmt(doc.totals?.direct_cost, 2)}</dd>
            {ex.project_name && <><dt>Project</dt><dd>{ex.project_name}</dd></>}
            {ex.supplier && <><dt>Supplier</dt><dd>{ex.supplier}</dd></>}
            {ex.plot_number && <><dt>Plot</dt><dd>{ex.plot_number}</dd></>}
          </dl>
        </Card>
        <Card title="Programme data found">
          <dl className="dl">
            <dt>Duration</dt><dd>{ex.duration_text ?? "—"}{ex.duration_days ? ` (${fmt(ex.duration_days, 1)} days)` : ""}{ex.duration_note && <div className="muted small">{ex.duration_note}</div>}</dd>
            <dt>Start / finish</dt><dd>{ex.start_date ?? ex.start_date_text ?? "—"} / {ex.finish_date ?? "—"}</dd>
            <dt>Milestones</dt><dd>{(ex.milestones || []).length || "none"}</dd>
            {ex.overhead_pct !== undefined && <><dt>Overhead / profit</dt><dd>{pct(ex.overhead_pct)} / {pct(ex.profit_pct)}</dd></>}
            {ex.total_manhours && <><dt>Total man-hours</dt><dd>{fmt(ex.total_manhours)}</dd></>}
          </dl>
          {pending && <p className="note">On approval, a stated duration updates the project’s estimated duration (contract documents update the contractual duration) and milestones are added to the programme.</p>}
        </Card>
        <Card title={`Validation (${doc.issues?.length ?? 0} document issues)`}>
          <div className="issue-counts">
            {Object.entries(doc.item_issue_counts || {}).map(([k, v]) => <span key={k} className={`chip ${k}`}>{k.replace(/_/g, " ")}: {String(v)}</span>)}
          </div>
          <ul className="issues">
            {(doc.issues || []).slice(0, 30).map((i: any, n: number) => <li key={n} className={i.severity}><b>{i.severity}</b> {i.message}</li>)}
          </ul>
        </Card>
      </div>

      {(ex.key_points?.length || ex.price_tags?.length || ex.summary) && (
        <Card title="Summary, qualifications & key points">
          {ex.summary && <p>{ex.summary}</p>}
          <ul className="bullets">{(ex.key_points || ex.price_tags || []).map((p: string, i: number) => <li key={i}>{p}</li>)}</ul>
        </Card>
      )}

      <div className="tabs">
        <button className={tab === "lines" ? "active" : ""} onClick={() => setTab("lines")}>Extracted lines ({doc.item_count})</button>
        <button className={tab === "cost" ? "active" : ""} onClick={() => setTab("cost")}>Cost summary lines ({doc.cost_line_count})</button>
        <button className={tab === "compare" ? "active" : ""} onClick={() => setTab("compare")}>Revision comparison {doc.has_comparison ? "" : "(none)"}</button>
        <button className={tab === "history" ? "active" : ""} onClick={() => setTab("history")}>Revision history ({doc.revisions?.length})</button>
      </div>
      {tab === "lines" && <LinesEditor doc={doc} editable={editable} locked={locked} onChanged={load} />}
      {tab === "cost" && <CostLinesEditor doc={doc} editable={editable} locked={locked} />}
      {tab === "compare" && <Comparison cmp={doc.comparison} />}
      {tab === "history" && (
        <Card>
          <table className="table">
            <thead><tr><th>Rev</th><th>Document</th><th>Status</th><th>Uploaded</th></tr></thead>
            <tbody>{doc.revisions.map((r: any) => (
              <tr key={r.id} className={r.id === doc.id ? "hl" : "clickable"} onClick={() => go(`documents/${r.id}`)}>
                <td>R{r.revision_no}</td><td>{r.title}</td><td><Badge text={r.status} /></td><td>{dateStr(r.uploaded_at)}</td>
              </tr>))}
            </tbody>
          </table>
        </Card>
      )}
      <ReviewActions doc={doc} onChanged={(d) => (d ? setDoc(d) : load())} />
    </div>
  );
}

function ReviewActions({ doc, onChanged }: { doc: Doc; onChanged: (d?: Doc) => void }) {
  const { can, go } = React.useContext(AppCtx);
  const [comment, setComment] = React.useState("");
  const [applyProg, setApplyProg] = React.useState(true);
  const [err, setErr] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);
  const act = async (fn: () => Promise<any>) => {
    setBusy(true);
    setErr(null);
    try { onChanged(await fn()); } catch (e) { setErr(e); } finally { setBusy(false); }
  };
  const errors = Object.entries(doc.item_issue_counts || {}).filter(([k]) => ["math_mismatch", "missing_description", "direct_mismatch"].includes(k)).reduce((a, [, v]) => a + Number(v), 0);
  return (
    <Card title="Review & approval" className="sticky-actions">
      <ErrorBox error={err} />
      {doc.status === "pending_review" && can("approve") && (
        <div className="review-form">
          <textarea placeholder="Review comment (required to reject)" value={comment} onChange={(e) => setComment(e.target.value)} />
          <label className="check"><input type="checkbox" checked={applyProg} onChange={(e) => setApplyProg(e.target.checked)} /> Apply programme data (durations, dates, milestones) on approval</label>
          {errors > 0 && <div className="warn">{errors} line(s) still have arithmetic or completeness errors.</div>}
          <div className="btn-row">
            <button className="btn primary" disabled={busy} onClick={() => act(() => api.post(`/api/documents/${doc.id}/approve`, { comment, apply_programme: applyProg }))}>Approve &amp; update database</button>
            <button className="btn danger" disabled={busy || !comment} onClick={() => act(() => api.post(`/api/documents/${doc.id}/reject`, { comment }))}>Reject</button>
          </div>
        </div>
      )}
      {doc.status === "pending_review" && !can("approve") && <p className="muted">A reviewer or admin approves this document. You can correct extracted values above.</p>}
      {doc.review_comment && <p><b>Review comment:</b> {doc.review_comment} <span className="muted">({doc.reviewed_by_name}, {dateStr(doc.reviewed_at)})</span></p>}
      <div className="btn-row">
        {["pending_review", "failed", "rejected"].includes(doc.status) && can("upload") && (
          <button className="btn ghost" disabled={busy} onClick={() => act(() => api.post(`/api/documents/${doc.id}/reprocess`))}>Re-run extraction</button>
        )}
        {!["approved", "superseded"].includes(doc.status) && can("admin") && (
          <button className="btn ghost danger" disabled={busy} onClick={() => act(async () => { await api.del(`/api/documents/${doc.id}`); go("documents"); })}>Delete document</button>
        )}
      </div>
    </Card>
  );
}

function LinesEditor({ doc, editable, locked, onChanged }: { doc: Doc; editable: boolean; locked: boolean; onChanged: () => void }) {
  const { meta } = React.useContext(AppCtx);
  const [rows, setRows] = React.useState<any[] | null>(null);
  const [total, setTotal] = React.useState(0);
  const [issuesOnly, setIssuesOnly] = React.useState(false);
  const [q, setQ] = React.useState("");
  const [page, setPage] = React.useState(1);
  const [reason, setReason] = React.useState("");
  const [err, setErr] = React.useState<unknown>(null);
  const size = 100;
  const load = React.useCallback(() => {
    api.get<{ total: number; rows: any[] }>(`/api/documents/${doc.id}/items${qs({ page, size, issues_only: issuesOnly, q })}`).then((r) => { setRows(r.rows); setTotal(r.total); });
  }, [doc.id, page, issuesOnly, q]);
  React.useEffect(load, [load]);
  const save = async (row: any, key: string, raw: string) => {
    const v = NUMS.has(key) ? (raw.trim() === "" ? null : Number(raw.replace(/,/g, ""))) : raw;
    if (NUMS.has(key) && v !== null && Number.isNaN(v)) return setErr(new Error(`“${raw}” is not a number`));
    if (v === row[key] || (v === "" && row[key] === null)) return;
    setErr(null);
    try {
      const upd = await api.patch<any>(`/api/items/${row.id}`, { changes: { [key]: v }, reason: locked ? reason : undefined });
      setRows((rs) => rs!.map((r) => (r.id === row.id ? upd : r)));
    } catch (e) { setErr(e); }
  };
  const addLine = async () => {
    try { await api.post(`/api/documents/${doc.id}/items`, { changes: { description: "New line" } }); onChanged(); load(); } catch (e) { setErr(e); }
  };
  const del = async (id: number) => {
    try { await api.del(`/api/items/${id}`); load(); onChanged(); } catch (e) { setErr(e); }
  };
  return (
    <Card
      title={`Lines (${fmt(total)})`}
      actions={
        <div className="inline-form">
          <label className="check"><input type="checkbox" checked={issuesOnly} onChange={(e) => { setPage(1); setIssuesOnly(e.target.checked); }} /> Only lines with issues</label>
          <input placeholder="Search" value={q} onChange={(e) => { setPage(1); setQ(e.target.value); }} />
          {editable && !locked && <button className="btn small" onClick={addLine}>+ Add line</button>}
        </div>
      }
    >
      {editable && locked && (
        <div className="inline-form override">
          <label>Reason for authorised correction <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Required before editing an approved record" style={{ minWidth: 320 }} /></label>
        </div>
      )}
      {editable && <p className="note">Click a cell to edit; changes save when you leave the cell and are re-validated. Every change is written to the audit log.</p>}
      <ErrorBox error={err} />
      {!rows ? <Spinner /> : (
        <div className="table-wrap">
          <table className="table grid-edit">
            <thead><tr><th>Issues</th>{ITEM_COLS.map((c) => <th key={c.key} className={c.num ? "num" : ""} style={{ minWidth: c.w }}>{c.label}</th>)}{editable && !locked && <th />}</tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className={r.issues?.some((i: any) => i.severity === "error") ? "row-error" : r.issues?.length ? "row-warn" : ""}>
                  <td className="issues-cell" title={(r.issues || []).map((i: any) => `${i.severity}: ${i.message}`).join("\n")}>
                    {(r.issues || []).map((i: any, n: number) => <span key={n} className={`dot ${i.severity}`} />)}{r.edited && <span className="edited" title="Edited by a user">✎</span>}
                  </td>
                  {ITEM_COLS.map((c) => (
                    <td key={c.key} className={c.num ? "num" : ""}>
                      {editable && c.key !== "source_ref" && (!locked || reason.trim().length >= 5) ? (
                        c.key === "discipline" ? (
                          <select defaultValue={r.discipline ?? ""} onChange={(e) => save(r, "discipline", e.target.value)}>
                            <option value="">—</option>
                            {meta.disciplines.map((d) => <option key={d}>{d}</option>)}
                          </select>
                        ) : (
                          <input className={`cell ${c.num ? "num" : ""}`} defaultValue={r[c.key] ?? ""} key={`${r.id}-${c.key}-${r[c.key]}`} onBlur={(e) => save(r, c.key, e.target.value)} />
                        )
                      ) : c.num ? fmt(r[c.key], 2) : c.key === "description" ? <span className="desc" title={r.description}>{r.description}</span> : (r[c.key] ?? "—")}
                    </td>
                  ))}
                  {editable && !locked && <td><button className="link danger" onClick={() => del(r.id)} title="Delete line">✕</button></td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {total > size && (
        <div className="pager">
          <button disabled={page === 1} onClick={() => setPage(page - 1)}>‹ Prev</button>
          <span>Page {page} of {Math.ceil(total / size)}</span>
          <button disabled={page * size >= total} onClick={() => setPage(page + 1)}>Next ›</button>
        </div>
      )}
    </Card>
  );
}

function CostLinesEditor({ doc, editable, locked }: { doc: Doc; editable: boolean; locked: boolean }) {
  const [rows, setRows] = React.useState<any[] | null>(null);
  const [reason, setReason] = React.useState("");
  const [err, setErr] = React.useState<unknown>(null);
  React.useEffect(() => { api.get<any[]>(`/api/documents/${doc.id}/cost-lines`).then(setRows); }, [doc.id]);
  if (!rows) return <Spinner />;
  if (!rows.length) return <Card><p className="muted">This document has no summary cost lines. If it is a cost document, its totals are derived from the priced lines when approved.</p></Card>;
  const save = async (r: any, k: string, raw: string) => {
    const v = NUMS.has(k) ? (raw.trim() === "" ? null : Number(raw.replace(/,/g, ""))) : raw;
    if (v === r[k]) return;
    try {
      const u = await api.patch<any>(`/api/cost-lines/${r.id}`, { changes: { [k]: v }, reason: locked ? reason : undefined });
      setRows(rows.map((x) => (x.id === r.id ? u : x)));
    } catch (e) { setErr(e); }
  };
  return (
    <Card title="Cost summary lines">
      {editable && locked && <div className="inline-form override"><label>Reason for authorised correction <input value={reason} onChange={(e) => setReason(e.target.value)} style={{ minWidth: 320 }} /></label></div>}
      <ErrorBox error={err} />
      <div className="table-wrap">
        <table className="table grid-edit">
          <thead><tr><th>Issues</th>{LINE_COLS.map((c) => <th key={c} className={NUMS.has(c) ? "num" : ""}>{c.replace("_", " ")}</th>)}<th>Basis</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td title={(r.issues || []).map((i: any) => i.message).join("\n")}>{(r.issues || []).map((i: any, n: number) => <span key={n} className={`dot ${i.severity}`} />)}</td>
                {LINE_COLS.map((c) => (
                  <td key={c} className={NUMS.has(c) ? "num" : ""}>
                    {editable && (!locked || reason.trim().length >= 5) ? <input className={`cell ${NUMS.has(c) ? "num" : ""}`} defaultValue={r[c] ?? ""} onBlur={(e) => save(r, c, e.target.value)} /> : NUMS.has(c) ? fmt(r[c]) : r[c] ?? "—"}
                  </td>
                ))}
                <td className="muted small">{r.basis}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export function Comparison({ cmp }: { cmp: any }) {
  if (!cmp || !cmp.summary) return <Card><p className="muted">No previous revision to compare with. Upload a revised BOQ or quotation as a revision of this document to see added, deleted and modified items.</p></Card>;
  const s = cmp.summary;
  const tone = (v: number) => (v > 0 ? "bad" : v < 0 ? "good" : "");
  const row = (r: any, kind: string) => {
    const a = r.new ?? r.previous;
    return (
      <tr key={`${kind}-${a.id}`} className={`cmp-${kind}`}>
        <td><Badge text={kind} /></td>
        <td>{a.source_ref}</td><td>{a.building ?? "—"}</td>
        <td className="desc" title={a.description}>{a.description}</td>
        <td>{a.unit}</td>
        <td className="num">{kind === "modified" ? <>{fmt(r.previous.qty, 2)} → <b>{fmt(r.new.qty, 2)}</b></> : fmt(a.qty, 2)}</td>
        <td className="num">{kind === "modified" ? <>{fmt(r.previous.unit_rate, 2)} → <b>{fmt(r.new.unit_rate, 2)}</b></> : fmt(a.unit_rate, 2)}</td>
        <td className={`num ${tone(r.cost_impact ?? 0)}`}>{fmt(r.cost_impact, 2)}</td>
      </tr>
    );
  };
  return (
    <Card title={`Comparison with revision R${cmp.previous_revision} (document #${cmp.previous_document_id})`}>
      <div className="kpis small">
        <div className="kpi"><div className="kpi-label">Previous total</div><div className="kpi-value">{fmt(s.previous_total)}</div></div>
        <div className="kpi"><div className="kpi-label">Revised total</div><div className="kpi-value">{fmt(s.new_total)}</div></div>
        <div className={`kpi ${s.variation > 0 ? "bad" : s.variation < 0 ? "good" : ""}`}><div className="kpi-label">Cost variation</div><div className="kpi-value">{fmt(s.variation)}</div><div className="kpi-sub">{pct(s.variation_pct, 2)} = (revised − previous) ÷ previous</div></div>
        <div className="kpi"><div className="kpi-label">Added / deleted / modified</div><div className="kpi-value">{s.added} / {s.deleted} / {s.modified}</div><div className="kpi-sub">{s.qty_changes} qty changes · {s.rate_changes} rate changes · {s.unchanged} unchanged</div></div>
        <div className="kpi"><div className="kpi-label">Impact: added / deleted / modified</div><div className="kpi-value small">{fmt(s.impact_added)} / {fmt(s.impact_deleted)} / {fmt(s.impact_modified)}</div></div>
      </div>
      <div className="table-wrap">
        <table className="table">
          <thead><tr><th>Change</th><th>Ref</th><th>Bldg</th><th>Description</th><th>Unit</th><th className="num">Qty</th><th className="num">Rate</th><th className="num">Cost impact</th></tr></thead>
          <tbody>
            {cmp.modified.map((r: any) => row(r, "modified"))}
            {cmp.added.map((r: any) => row(r, "added"))}
            {cmp.deleted.map((r: any) => row(r, "deleted"))}
          </tbody>
        </table>
      </div>
      {cmp.cost_lines?.length > 0 && (
        <>
          <h4>Cost summary lines</h4>
          <table className="table compact">
            <thead><tr><th>Change</th><th>Line</th><th className="num">Previous selling</th><th className="num">Revised selling</th></tr></thead>
            <tbody>{cmp.cost_lines.map((c: any) => <tr key={c.key}><td><Badge text={c.status} /></td><td>{c.label}</td><td className="num">{fmt(c.from)}</td><td className="num">{fmt(c.to)}</td></tr>)}</tbody>
          </table>
        </>
      )}
    </Card>
  );
}
