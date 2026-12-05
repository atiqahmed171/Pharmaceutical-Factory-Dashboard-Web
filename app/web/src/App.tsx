import React from "react";
import { api, ApiError, Dashboard as DashT, Filters, Meta, Project, qs, User } from "./api";
import { ErrorBox, Spinner } from "./ui";
import Login from "./pages/Login";
import Overview from "./pages/Overview";
import Disciplines from "./pages/Disciplines";
import Buildings from "./pages/Buildings";
import Documents from "./pages/Documents";
import DocumentReview from "./pages/DocumentReview";
import Revisions from "./pages/Revisions";
import Quantities from "./pages/Quantities";
import Programme from "./pages/Programme";
import Insights from "./pages/Insights";
import Reports from "./pages/Reports";
import Admin from "./pages/Admin";
import AuditPage from "./pages/Audit";
import Settings from "./pages/Settings";

export type Ctx = {
  user: User;
  meta: Meta;
  project: Project;
  projects: Project[];
  filters: Filters;
  setFilters: (f: Filters) => void;
  go: (route: string) => void;
  reloadProject: () => void;
  can: (perm: string) => boolean;
  version: number;
};
export const AppCtx = React.createContext<Ctx>(null as unknown as Ctx);

const NAV: { route: string; label: string; icon: string; perm?: string; group?: string }[] = [
  { route: "overview", label: "Dashboard", icon: "▦", group: "Analysis" },
  { route: "disciplines", label: "Disciplines", icon: "◧" },
  { route: "buildings", label: "Plots & Buildings", icon: "▥" },
  { route: "quantities", label: "Quantities", icon: "≡" },
  { route: "programme", label: "Programme", icon: "◷" },
  { route: "insights", label: "AI Insights", icon: "✦" },
  { route: "documents", label: "Documents", icon: "⬆", group: "Data" },
  { route: "revisions", label: "Revisions", icon: "⇄" },
  { route: "reports", label: "Reports", icon: "⎙" },
  { route: "settings", label: "Project settings", icon: "⚙", group: "Administration" },
  { route: "audit", label: "Audit log", icon: "☰", perm: "approve" },
  { route: "admin", label: "Users & backup", icon: "👤", perm: "admin" },
];

function useHashRoute(): [string, (r: string) => void] {
  const get = () => window.location.hash.replace(/^#\/?/, "") || "overview";
  const [route, setRoute] = React.useState(get());
  React.useEffect(() => {
    const h = () => setRoute(get());
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  return [route, (r: string) => (window.location.hash = `#/${r}`)];
}

export default function App() {
  const [user, setUser] = React.useState<User | null | undefined>(undefined);
  const [meta, setMeta] = React.useState<Meta | null>(null);
  const [projects, setProjects] = React.useState<Project[]>([]);
  const [pid, setPid] = React.useState<number | null>(() => Number(localStorage.getItem("pcm.project")) || null);
  const [filters, setFilters] = React.useState<Filters>({});
  const [route, go] = useHashRoute();
  const [navOpen, setNavOpen] = React.useState(false);
  const [err, setErr] = React.useState<unknown>(null);
  const [version, setVersion] = React.useState(0);

  React.useEffect(() => {
    api.get<User>("/api/auth/me").then(setUser, () => setUser(null));
    const h = () => setUser(null);
    window.addEventListener("pcm:unauthorized", h);
    return () => window.removeEventListener("pcm:unauthorized", h);
  }, []);

  const loadProjects = React.useCallback(() => {
    Promise.all([api.get<Meta>("/api/meta"), api.get<Project[]>("/api/projects")]).then(([m, ps]) => {
      setMeta(m);
      setProjects(ps);
      setPid((cur) => (cur && ps.some((p) => p.id === cur) ? cur : ps[0]?.id ?? null));
      setVersion((v) => v + 1);
    }, setErr);
  }, []);
  React.useEffect(() => {
    if (user) loadProjects();
  }, [user, loadProjects]);
  React.useEffect(() => {
    if (pid) localStorage.setItem("pcm.project", String(pid));
    setFilters({});
  }, [pid]);

  if (user === undefined) return <div className="center-screen"><Spinner /></div>;
  if (user === null) return <Login onLogin={setUser} />;
  if (err) return <div className="center-screen"><ErrorBox error={err} /></div>;
  if (!meta) return <div className="center-screen"><Spinner /></div>;
  const project = projects.find((p) => p.id === pid);
  const can = (perm: string) => user.permissions.includes(perm);

  const logout = async () => {
    await api.post("/api/auth/logout");
    setUser(null);
  };

  const [page, ...rest] = route.split("/");
  if (!project) {
    return (
      <div className="center-screen">
        <div className="card" style={{ maxWidth: 520 }}>
          <h3>No project yet</h3>
          {can("admin") ? <Settings.NewProject onCreated={loadProjects} /> : <p>Ask an administrator to create a project.</p>}
        </div>
      </div>
    );
  }
  const ctx: Ctx = { user, meta, project, projects, filters, setFilters, go, reloadProject: loadProjects, can, version };
  let body: React.ReactNode;
  switch (page) {
    case "disciplines": body = <Disciplines />; break;
    case "buildings": body = <Buildings />; break;
    case "quantities": body = <Quantities />; break;
    case "programme": body = <Programme />; break;
    case "insights": body = <Insights />; break;
    case "documents": body = rest[0] ? <DocumentReview id={Number(rest[0])} /> : <Documents />; break;
    case "revisions": body = <Revisions />; break;
    case "reports": body = <Reports />; break;
    case "settings": body = <Settings />; break;
    case "audit": body = <AuditPage />; break;
    case "admin": body = <Admin />; break;
    default: body = <Overview />;
  }
  let lastGroup = "";
  return (
    <AppCtx.Provider value={ctx}>
      <div className={`shell ${navOpen ? "nav-open" : ""}`}>
        <aside className="sidebar">
          <div className="brand">
            <img src={`/api/projects/${project.id}/logo`} alt="" onError={(e) => ((e.target as HTMLImageElement).style.display = "none")} />
            <div>
              <div className="brand-title">Cost Management</div>
              <div className="brand-sub">Estimation &amp; tender platform</div>
            </div>
          </div>
          <nav>
            {NAV.filter((n) => !n.perm || can(n.perm)).map((n) => {
              const head = n.group && n.group !== lastGroup ? n.group : null;
              if (n.group) lastGroup = n.group;
              return (
                <React.Fragment key={n.route}>
                  {head && <div className="nav-group">{head}</div>}
                  <a href={`#/${n.route}`} className={page === n.route || (!page && n.route === "overview") ? "active" : ""} onClick={() => setNavOpen(false)}>
                    <span className="nav-icon">{n.icon}</span>
                    {n.label}
                  </a>
                </React.Fragment>
              );
            })}
          </nav>
          <div className="sidebar-foot">
            <div className="who">
              {user.name}
              <span className="role">{user.role}</span>
            </div>
            <button className="link light" onClick={logout}>Sign out</button>
          </div>
        </aside>
        <div className="main">
          <header className="topbar">
            <button className="hamburger" onClick={() => setNavOpen(!navOpen)} aria-label="Menu">☰</button>
            <select className="project-select" value={project.id} onChange={(e) => setPid(Number(e.target.value))}>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <div className="topbar-right">
              <span className={`ai-pill ${meta.ai_available ? "on" : "off"}`} title={meta.ai_available ? "Claude AI extraction is configured" : "Set ANTHROPIC_API_KEY on the server to enable AI extraction / OCR and AI insights"}>
                AI {meta.ai_available ? "on" : "off"}
              </span>
            </div>
          </header>
          {user.must_change_password && <PasswordBanner />}
          <main className="content">{body}</main>
        </div>
      </div>
    </AppCtx.Provider>
  );
}

function PasswordBanner() {
  const [open, setOpen] = React.useState(false);
  const [cur, setCur] = React.useState("");
  const [nw, setNw] = React.useState("");
  const [msg, setMsg] = React.useState<string | null>(null);
  return (
    <div className="banner">
      Please change your initial password.{" "}
      {!open ? (
        <button className="link" onClick={() => setOpen(true)}>Change now</button>
      ) : (
        <form
          className="inline-form"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await api.post("/api/auth/password", { current_password: cur, new_password: nw });
              setMsg("Password changed.");
              setOpen(false);
            } catch (er) {
              setMsg((er as ApiError).message);
            }
          }}
        >
          <input type="password" placeholder="Current password" value={cur} onChange={(e) => setCur(e.target.value)} />
          <input type="password" placeholder="New password (10+ characters)" value={nw} onChange={(e) => setNw(e.target.value)} />
          <button className="btn small">Save</button>
        </form>
      )}
      {msg && <span className="muted"> {msg}</span>}
    </div>
  );
}

/* ---------- shared filter bar + dashboard data hook ---------- */
export function FilterBar({ options, show = ["plot", "building", "discipline", "division", "doc_type", "cost_category"] }: { options?: DashT["options"]; show?: (keyof Filters)[] }) {
  const { filters, setFilters, meta, project } = React.useContext(AppCtx);
  if (!options) return null;
  const set = (k: keyof Filters, v: string) => setFilters({ ...filters, [k]: v || undefined });
  const label: Record<string, string> = { plot: "Plot", building: "Building", discipline: "Discipline", division: "BOQ division", doc_type: "Document type", cost_category: "Cost category" };
  const opts: Record<string, string[]> = {
    plot: options.plots, building: options.buildings, discipline: options.disciplines, division: options.divisions,
    doc_type: options.doc_types, cost_category: options.cost_categories,
  };
  const name = (k: string, v: string) =>
    k === "building" ? (project.buildings?.[v] ? `${v} – ${project.buildings[v]}` : v) : k === "doc_type" ? meta.doc_types[v] ?? v : v.replace(/_/g, " ");
  const active = Object.values(filters).some(Boolean);
  return (
    <div className="filterbar">
      {show.map((k) => (
        <label key={k}>
          <span>{label[k]}</span>
          <select value={filters[k] ?? ""} onChange={(e) => set(k, e.target.value)}>
            <option value="">All</option>
            {opts[k].map((o) => (
              <option key={o} value={o}>{name(k, o)}</option>
            ))}
          </select>
        </label>
      ))}
      {active && <button className="btn ghost small" onClick={() => setFilters({})}>Clear filters</button>}
    </div>
  );
}

export function useDashboard() {
  const { project, filters, version } = React.useContext(AppCtx);
  const [state, setState] = React.useState<{ data: DashT | null; error: unknown; loading: boolean }>({ data: null, error: null, loading: true });
  React.useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true }));
    api.get<DashT>(`/api/projects/${project.id}/dashboard${qs(filters)}`).then(
      (d) => live && setState({ data: d, error: null, loading: false }),
      (e) => live && setState({ data: null, error: e, loading: false }),
    );
    return () => {
      live = false;
    };
  }, [project.id, JSON.stringify(filters), version]);
  return state;
}
