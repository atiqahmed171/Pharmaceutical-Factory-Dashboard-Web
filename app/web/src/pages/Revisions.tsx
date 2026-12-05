import React from "react";
import { AppCtx } from "../App";
import { api } from "../api";
import { Badge, Card, dateStr, ErrorBox, fmt, pct, Spinner, useAsync } from "../ui";

export default function Revisions() {
  const { project, go } = React.useContext(AppCtx);
  const { data, error } = useAsync(() => api.get<any[]>(`/api/projects/${project.id}/revisions`), [project.id]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner />;
  const multi = data.filter((s) => s.documents.length > 1);
  return (
    <div>
      <div className="page-head"><h1>Document revisions</h1></div>
      <p className="muted">
        Every upload is kept. A new revision of a BOQ or quotation is compared with the previous one; when it is approved, the older approved
        revision becomes <i>superseded</i> (kept for history, excluded from totals). Approved records are never overwritten.
      </p>
      {multi.length === 0 && <Card><p className="muted">No document has more than one revision yet. Upload a revised file with the same name (e.g. “… R5.xlsx”) or choose “Revision of” when uploading.</p></Card>}
      {multi.map((s) => (
        <Card key={s.series_key} title={s.documents[s.documents.length - 1].title}>
          <table className="table">
            <thead><tr><th>Rev</th><th>Title</th><th>Status</th><th>Uploaded</th><th className="num">Added</th><th className="num">Deleted</th><th className="num">Modified</th><th className="num">Qty / rate changes</th><th className="num">Cost variation</th><th className="num">%</th></tr></thead>
            <tbody>
              {s.documents.map((d: any) => {
                const c = d.comparison_summary;
                return (
                  <tr key={d.id} className="clickable" onClick={() => go(`documents/${d.id}`)}>
                    <td>R{d.revision_no}</td><td>{d.title}</td><td><Badge text={d.status} /></td><td>{dateStr(d.uploaded_at)}</td>
                    <td className="num">{c ? c.added : "—"}</td><td className="num">{c ? c.deleted : "—"}</td><td className="num">{c ? c.modified : "—"}</td>
                    <td className="num">{c ? `${c.qty_changes} / ${c.rate_changes}` : "—"}</td>
                    <td className={`num ${c && c.variation > 0 ? "bad" : c && c.variation < 0 ? "good" : ""}`}>{c ? fmt(c.variation) : "—"}</td>
                    <td className="num">{c ? pct(c.variation_pct, 2) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      ))}
      <Card title={`Single-revision documents (${data.length - multi.length})`}>
        <table className="table compact">
          <tbody>{data.filter((s) => s.documents.length === 1).map((s) => { const d = s.documents[0]; return (
            <tr key={d.id} className="clickable" onClick={() => go(`documents/${d.id}`)}><td>#{d.id}</td><td>{d.title}</td><td><Badge text={d.status} /></td><td>{dateStr(d.uploaded_at)}</td></tr>); })}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
