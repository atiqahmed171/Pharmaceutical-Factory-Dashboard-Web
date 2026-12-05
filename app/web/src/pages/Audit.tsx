import React from "react";
import { AppCtx } from "../App";
import { api, qs } from "../api";
import { Card, dateStr, ErrorBox, Spinner } from "../ui";

export default function AuditPage() {
  const { project } = React.useContext(AppCtx);
  const [action, setAction] = React.useState("");
  const [page, setPage] = React.useState(1);
  const [data, setData] = React.useState<any>(null);
  const [err, setErr] = React.useState<unknown>(null);
  React.useEffect(() => { api.get(`/api/audit${qs({ project_id: project.id, action, page, size: 100 })}`).then(setData, setErr); }, [project.id, action, page]);
  return (
    <div>
      <div className="page-head"><h1>Audit log</h1></div>
      <Card
        title={data ? `${data.total} events` : "Events"}
        actions={
          <select value={action} onChange={(e) => { setPage(1); setAction(e.target.value); }}>
            <option value="">All actions</option>
            {["auth", "document", "item", "cost_line", "project", "milestone", "insight", "export", "user", "admin"].map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        }
      >
        <ErrorBox error={err} />
        {!data ? <Spinner /> : (
          <div className="table-wrap">
            <table className="table compact">
              <thead><tr><th>When (UTC)</th><th>User</th><th>Action</th><th>Entity</th><th>Detail</th><th>IP</th></tr></thead>
              <tbody>
                {data.rows.map((r: any) => (
                  <tr key={r.id}>
                    <td>{dateStr(r.at)}</td><td>{r.user_email}</td><td><code>{r.action}</code></td>
                    <td>{r.entity ? `${r.entity} #${r.entity_id}` : "—"}</td>
                    <td className="detail"><code>{JSON.stringify(r.detail)}</code></td><td>{r.ip ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && data.total > 100 && (
          <div className="pager">
            <button disabled={page === 1} onClick={() => setPage(page - 1)}>‹ Newer</button><span>Page {page}</span>
            <button disabled={page * 100 >= data.total} onClick={() => setPage(page + 1)}>Older ›</button>
          </div>
        )}
      </Card>
    </div>
  );
}
