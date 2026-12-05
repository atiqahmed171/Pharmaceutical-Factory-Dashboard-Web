import React from "react";
import { AppCtx } from "../App";
import { api, qs } from "../api";
import { Badge, Card, DataTable, dateStr, ErrorBox, fmt, Spinner } from "../ui";

type Doc = Record<string, any>;

export default function Documents() {
  const { project, meta, can, go } = React.useContext(AppCtx);
  const [docs, setDocs] = React.useState<Doc[] | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [status, setStatus] = React.useState("");
  const [dtype, setDtype] = React.useState("");
  const [q, setQ] = React.useState("");
  const load = React.useCallback(() => {
    api.get<Doc[]>(`/api/projects/${project.id}/documents${qs({ status, doc_type: dtype, q })}`).then(setDocs, setErr);
  }, [project.id, status, dtype, q]);
  React.useEffect(load, [load]);
  const busy = docs?.some((d) => d.status === "uploaded" || d.status === "processing");
  React.useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 2500);
    return () => clearInterval(t);
  }, [busy, load]);

  const counts = (docs ?? []).reduce<Record<string, number>>((a, d) => ((a[d.status] = (a[d.status] ?? 0) + 1), a), {});
  return (
    <div>
      <div className="page-head"><h1>Documents</h1></div>
      {can("upload") && <Uploader docs={docs ?? []} onDone={load} />}
      <Card
        title="Document register"
        actions={
          <div className="inline-form">
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All statuses</option>
              {["pending_review", "processing", "approved", "rejected", "superseded", "failed"].map((s) => (
                <option key={s} value={s}>{s.replace("_", " ")} {counts[s] ? `(${counts[s]})` : ""}</option>
              ))}
            </select>
            <select value={dtype} onChange={(e) => setDtype(e.target.value)}>
              <option value="">All types</option>
              {Object.entries(meta.doc_types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <input placeholder="Search title / file" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        }
      >
        <ErrorBox error={err} />
        {!docs ? <Spinner /> : (
          <DataTable
            rows={docs}
            onRow={(d) => go(`documents/${d.id}`)}
            empty="No documents yet. Upload BOQs, quotations, programmes or contracts above."
            cols={[
              { key: "id", label: "#", num: true, render: (d) => d.id },
              { key: "title", label: "Title", width: 240, render: (d) => <><b>{d.title}</b><div className="muted small">{d.filename}</div></> },
              { key: "doc_type", label: "Type", render: (d) => <>{d.doc_type_label}{d.doc_type_source && <div className="muted small">by {d.doc_type_source}{d.doc_type_confidence ? ` · ${Math.round(d.doc_type_confidence * 100)}%` : ""}</div>}</> },
              { key: "revision_no", label: "Rev", num: true, render: (d) => `R${d.revision_no}` },
              { key: "status", label: "Status", render: (d) => <Badge text={d.status} /> },
              { key: "item_count", label: "Lines", num: true, render: (d) => fmt(d.item_count) },
              { key: "issue_count", label: "Doc issues", num: true, render: (d) => (d.issue_count ? <span className="warn">{d.issue_count}</span> : "0") },
              { key: "uploaded_at", label: "Uploaded", render: (d) => <>{dateStr(d.uploaded_at)}<div className="muted small">{d.uploaded_by_name}</div></> },
              { key: "reviewed_at", label: "Reviewed", render: (d) => d.reviewed_at ? <>{dateStr(d.reviewed_at)}<div className="muted small">{d.reviewed_by_name}</div></> : "—" },
            ]}
          />
        )}
      </Card>
    </div>
  );
}

function Uploader({ docs, onDone }: { docs: Doc[]; onDone: () => void }) {
  const { project, meta } = React.useContext(AppCtx);
  const [files, setFiles] = React.useState<File[]>([]);
  const [dtype, setDtype] = React.useState("");
  const [revOf, setRevOf] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [msg, setMsg] = React.useState<string | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [drag, setDrag] = React.useState(false);
  const input = React.useRef<HTMLInputElement>(null);
  const add = (fl: FileList | null) => fl && setFiles((f) => [...f, ...Array.from(fl)]);
  const submit = async () => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f));
      if (dtype) fd.append("doc_type", dtype);
      if (revOf) fd.append("revision_of", revOf);
      const created = await api.upload<Doc[]>(`/api/projects/${project.id}/documents`, fd);
      setMsg(`${created.length} document(s) uploaded. Extraction is running; each will move to “pending review” when ready.`);
      setFiles([]);
      setRevOf("");
      onDone();
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title="Upload documents">
      <div
        className={`dropzone ${drag ? "drag" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}
        onClick={() => input.current?.click()}
      >
        <input ref={input} type="file" multiple hidden accept={meta.allowed_extensions.join(",")} onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
        <div className="dz-icon">⬆</div>
        <div><b>Drop files here</b> or click to choose</div>
        <div className="muted small">
          BOQs, revised BOQs, quotations, price schedules, estimates, man-hour schedules, programmes, contracts, client comments ·
          Excel, PDF (incl. scanned), Word, images · up to {meta.max_upload_mb} MB each
        </div>
      </div>
      {files.length > 0 && (
        <div className="upload-list">
          {files.map((f, i) => (
            <div key={i} className="upload-row">
              <span>{f.name}</span><span className="muted">{(f.size / 1024 / 1024).toFixed(2)} MB</span>
              <button className="link" onClick={() => setFiles(files.filter((_, j) => j !== i))}>remove</button>
            </div>
          ))}
          <div className="inline-form">
            <label>Type
              <select value={dtype} onChange={(e) => setDtype(e.target.value)}>
                <option value="">Auto-detect</option>
                {Object.entries(meta.doc_types).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            <label>Revision of
              <select value={revOf} onChange={(e) => setRevOf(e.target.value)} disabled={files.length !== 1}>
                <option value="">{files.length === 1 ? "Auto (match by file name)" : "Auto (one file at a time to choose)"}</option>
                {docs.filter((d) => ["approved", "pending_review"].includes(d.status)).map((d) => (
                  <option key={d.id} value={d.id}>#{d.id} {d.title} (R{d.revision_no})</option>
                ))}
              </select>
            </label>
            <button className="btn primary" disabled={busy} onClick={submit}>{busy ? "Uploading…" : `Upload ${files.length} file(s)`}</button>
          </div>
        </div>
      )}
      {!meta.ai_available && <p className="note warn">AI extraction is off on this server: Excel BOQs and ruled PDF/Word tables are parsed by rules; scanned PDFs and images need the AI service (ANTHROPIC_API_KEY).</p>}
      {msg && <div className="ok-box">{msg}</div>}
      <ErrorBox error={err} />
    </Card>
  );
}
