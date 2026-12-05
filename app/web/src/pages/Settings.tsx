import React from "react";
import { AppCtx } from "../App";
import { api } from "../api";
import { Card, ErrorBox } from "../ui";

const FIELDS: { k: string; label: string; type?: string; perm?: string }[] = [
  { k: "name", label: "Project name", perm: "approve" },
  { k: "client", label: "Client" },
  { k: "location", label: "Location" },
  { k: "currency", label: "Currency", perm: "approve" },
  { k: "contract_type", label: "Contract type" },
  { k: "contractual_days", label: "Contractual duration (days)", type: "number", perm: "approve" },
  { k: "contractual_days_source", label: "Source of contractual duration" },
  { k: "built_up_area", label: "Built-up area (m²)", type: "number" },
  { k: "budget", label: "Budget (for overrun checks)", type: "number", perm: "approve" },
  { k: "overhead_pct", label: "Default overhead % (only for documents without an overhead split)", type: "number", perm: "approve" },
  { k: "profit_pct", label: "Default profit %", type: "number", perm: "approve" },
];

function Settings() {
  const { project, can, reloadProject } = React.useContext(AppCtx);
  const [form, setForm] = React.useState<any>({});
  const [bld, setBld] = React.useState("");
  const [err, setErr] = React.useState<unknown>(null);
  const [msg, setMsg] = React.useState<string | null>(null);
  React.useEffect(() => {
    const f: any = {};
    FIELDS.forEach((x) => (f[x.k] = project[x.k] ?? ""));
    f.contractual_days_verified = !!project.contractual_days_verified;
    setForm(f);
    setBld(Object.entries(project.buildings || {}).map(([k, v]) => `${k} = ${v}`).join("\n"));
  }, [project]);
  const save = async () => {
    setErr(null); setMsg(null);
    const body: any = {};
    for (const x of FIELDS) {
      if (x.perm && !can(x.perm)) continue;
      const v = form[x.k];
      body[x.k] = v === "" ? null : x.type === "number" ? Number(v) : v;
    }
    if (can("approve")) {
      body.contractual_days_verified = form.contractual_days_verified;
      body.buildings = Object.fromEntries(bld.split("\n").map((l) => l.split("=").map((s) => s.trim())).filter((p) => p[0]).map((p) => [p[0], p[1] ?? ""]));
    }
    try { await api.patch(`/api/projects/${project.id}`, body); setMsg("Saved."); reloadProject(); } catch (e) { setErr(e); }
  };
  const uploadLogo = async (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    try { await api.upload(`/api/projects/${project.id}/logo`, fd); setMsg("Logo updated. Reload the page to see it."); } catch (e) { setErr(e); }
  };
  return (
    <div>
      <div className="page-head"><h1>Project settings</h1></div>
      <ErrorBox error={err} />
      {msg && <div className="ok-box">{msg}</div>}
      <Card title="Project information" actions={can("programme") && <button className="btn primary small" onClick={save}>Save changes</button>}>
        <div className="form-grid">
          {FIELDS.map((x) => (
            <label key={x.k}>{x.label}
              <input type={x.type ?? "text"} value={form[x.k] ?? ""} disabled={!can("programme") || (!!x.perm && !can(x.perm))} onChange={(e) => setForm({ ...form, [x.k]: e.target.value })} />
            </label>
          ))}
          <label className="check"><input type="checkbox" checked={!!form.contractual_days_verified} disabled={!can("approve")} onChange={(e) => setForm({ ...form, contractual_days_verified: e.target.checked })} /> Contractual duration verified against the contract</label>
        </div>
        <label className="block">Buildings (one per line: CODE = name)
          <textarea rows={8} value={bld} disabled={!can("approve")} onChange={(e) => setBld(e.target.value)} />
        </label>
        <p className="note">Changes to contractual or commercial values are restricted to reviewers and admins and are written to the audit log with before/after values.</p>
      </Card>
      {can("admin") && (
        <Card title="Company logo">
          <img src={`/api/projects/${project.id}/logo`} alt="" style={{ maxHeight: 80 }} onError={(e) => ((e.target as HTMLImageElement).style.display = "none")} />
          <input type="file" accept=".png,.jpg,.jpeg" onChange={(e) => e.target.files?.[0] && uploadLogo(e.target.files[0])} />
        </Card>
      )}
      {can("admin") && <Card title="New project"><NewProject onCreated={reloadProject} /></Card>}
    </div>
  );
}

function NewProject({ onCreated }: { onCreated: () => void }) {
  const [f, setF] = React.useState({ code: "", name: "", client: "", location: "", currency: "SAR", contractual_days: "" });
  const [err, setErr] = React.useState<unknown>(null);
  const [msg, setMsg] = React.useState<string | null>(null);
  const create = async () => {
    try {
      await api.post("/api/projects", { ...f, contractual_days: f.contractual_days ? Number(f.contractual_days) : null, contractual_days_source: f.contractual_days ? "Entered at project creation" : null });
      setMsg("Project created – pick it in the project selector at the top.");
      onCreated();
    } catch (e) { setErr(e); }
  };
  return (
    <div>
      <ErrorBox error={err} />
      {msg && <div className="ok-box">{msg}</div>}
      <div className="form-grid">
        {(["code", "name", "client", "location", "currency", "contractual_days"] as const).map((k) => (
          <label key={k}>{k.replace("_", " ")}<input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>
        ))}
      </div>
      <button className="btn primary small" disabled={!f.code || !f.name} onClick={create}>Create project</button>
    </div>
  );
}

Settings.NewProject = NewProject;
export default Settings;
