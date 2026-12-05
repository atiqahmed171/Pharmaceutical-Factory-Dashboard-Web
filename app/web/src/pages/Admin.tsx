import React from "react";
import { AppCtx } from "../App";
import { api, User } from "../api";
import { Badge, Card, dateStr, ErrorBox, Spinner, useAsync } from "../ui";

const ROLE_HELP: Record<string, string> = {
  admin: "Everything, incl. users, project settings, authorised corrections of approved records, backups",
  reviewer: "Approve / reject documents, change commercial settings, manage insights; plus estimator rights",
  estimator: "Upload documents, correct extracted data, run analyses, update programme",
  viewer: "Read dashboards and download reports",
};

export default function Admin() {
  const { meta, user: me } = React.useContext(AppCtx);
  const users = useAsync(() => api.get<User[]>("/api/users"), []);
  const [form, setForm] = React.useState({ email: "", name: "", role: "viewer", password: "" });
  const [err, setErr] = React.useState<unknown>(null);
  const [msg, setMsg] = React.useState<string | null>(null);
  const create = async () => {
    setErr(null); setMsg(null);
    try { await api.post("/api/users", form); setMsg(`User ${form.email} created; they must change the password at first sign-in.`); setForm({ email: "", name: "", role: "viewer", password: "" }); users.reload(); } catch (e) { setErr(e); }
  };
  const patch = async (id: number, body: any) => {
    setErr(null);
    try { await api.patch(`/api/users/${id}`, body); users.reload(); } catch (e) { setErr(e); }
  };
  return (
    <div>
      <div className="page-head"><h1>Users, roles &amp; backup</h1></div>
      <ErrorBox error={err} />
      {msg && <div className="ok-box">{msg}</div>}
      <Card title="Users">
        {!users.data ? <Spinner /> : (
          <table className="table">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Last sign-in</th><th /></tr></thead>
            <tbody>
              {users.data.map((u) => (
                <tr key={u.id}>
                  <td>{u.name}</td><td>{u.email}</td>
                  <td>
                    <select value={u.role} disabled={u.id === me.id} onChange={(e) => patch(u.id, { role: e.target.value })}>
                      {meta.roles.map((r) => <option key={r}>{r}</option>)}
                    </select>
                  </td>
                  <td><Badge text={u.active ? "active" : "disabled"} /></td>
                  <td>{dateStr(u.last_login)}</td>
                  <td className="btn-row">
                    {u.id !== me.id && <button className="link" onClick={() => patch(u.id, { active: !u.active })}>{u.active ? "Disable" : "Enable"}</button>}
                    {u.id !== me.id && <ResetPw onReset={(pw) => patch(u.id, { password: pw })} />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <h4>Add user</h4>
        <div className="inline-form">
          <input placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <input placeholder="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>{meta.roles.map((r) => <option key={r}>{r}</option>)}</select>
          <input placeholder="Initial password (10+ chars)" type="text" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <button className="btn small primary" disabled={!form.email || !form.name || form.password.length < 10} onClick={create}>Create</button>
        </div>
        <ul className="role-help">{Object.entries(ROLE_HELP).map(([r, h]) => <li key={r}><b>{r}</b>: {h}</li>)}</ul>
      </Card>
      <Card title="Backup">
        <p>Download a consistent snapshot of the database plus all uploaded documents. Schedule this (or volume snapshots on your host) for regular backups.</p>
        <a className="btn" href="/api/admin/backup">⬇ Download backup (.zip)</a>{" "}
        <a className="btn ghost" href="/api/admin/backup?include_files=false">Database only</a>
      </Card>
    </div>
  );
}

function ResetPw({ onReset }: { onReset: (pw: string) => void }) {
  const [open, setOpen] = React.useState(false);
  const [pw, setPw] = React.useState("");
  if (!open) return <button className="link" onClick={() => setOpen(true)}>Reset password</button>;
  return (
    <span className="inline-form">
      <input placeholder="New password" value={pw} onChange={(e) => setPw(e.target.value)} />
      <button className="btn small" disabled={pw.length < 10} onClick={() => { onReset(pw); setOpen(false); setPw(""); }}>Set</button>
    </span>
  );
}
