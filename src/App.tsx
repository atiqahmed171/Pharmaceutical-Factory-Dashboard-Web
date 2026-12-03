import { useEffect, useMemo, useState } from 'react';
import { DISCIPLINES } from './calc';
import { exportExcel, exportPdf } from './export';
import type { DashboardData, Filters } from './types';
import Overview from './tabs/Overview';
import Scope from './tabs/Scope';
import Brands from './tabs/Brands';
import Risks from './tabs/Risks';
import LongLead from './tabs/LongLead';
import Quantities from './tabs/Quantities';
import ValueEng from './tabs/ValueEng';
import DataQuality from './tabs/DataQuality';
import Downloads from './tabs/Downloads';
import Edit from './tabs/Edit';
import { EditCtx } from './editing';
import { applyEdits, countEdits, loadEdits, saveEdits, type Edits } from './edits';

const TABS = [
  { id: 'overview', label: 'Main Dashboard' },
  { id: 'scope', label: '1 · Scope of Work' },
  { id: 'brands', label: '2 · Specified vs Proposed Brands' },
  { id: 'risks', label: '3 · High-Risk Items' },
  { id: 'lead', label: '4 · Long Lead Items' },
  { id: 'qty', label: '5 · Quantity & Cost Analysis' },
  { id: 've', label: '6 · Value Engineering' },
  { id: 'dq', label: 'Data Review' },
  { id: 'edit', label: '✎ Edit data' },
  { id: 'dl', label: 'Downloads' },
] as const;
type TabId = (typeof TABS)[number]['id'];

const ALL: Filters = { building: 'ALL', floor: 'ALL', discipline: 'ALL' };

export default function App() {
  const [base, setBase] = useState<DashboardData | null>(null);
  const [edits, setEditsState] = useState<Edits>({});
  const d = useMemo(() => (base ? applyEdits(base, edits) : null), [base, edits]);
  const setEdits = (e: Edits) => { setEditsState(e); if (base) saveEdits(base, e); };
  const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<TabId>(() => (TABS.find((t) => t.id === location.hash.slice(1))?.id ?? 'overview'));
  const [f, setF] = useState<Filters>(ALL);
  const [busy, setBusy] = useState<string | null>(null);
  const [editOn, setEditOn] = useState(false);

  useEffect(() => {
    // A standalone HTML build embeds the data as window.__DASHBOARD_DATA__.
    const embedded = (window as unknown as { __DASHBOARD_DATA__?: DashboardData }).__DASHBOARD_DATA__;
    (embedded ? Promise.resolve(embedded) : fetch('./data/dashboard-data.json')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)))))
      .then((x: DashboardData) => { setBase(x); setEditsState(loadEdits(x)); })
      .catch((e) => setErr(String(e)));
  }, []);
  useEffect(() => { history.replaceState(null, '', `#${tab}`); }, [tab]);
  useEffect(() => { if (d?.project.name) document.title = `${d.project.name} – Project Dashboard`; }, [d]);
  useEffect(() => {
    const onHash = () => { const t = TABS.find((x) => x.id === location.hash.slice(1)); if (t) setTab(t.id); };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const options = useMemo(() => {
    if (!d) return { buildings: [], floors: [] };
    const used = new Set(d.items.map((i) => i.building));
    const floors = [...new Set(d.items.map((i) => i.floor ?? 'Not specified'))].sort();
    return { buildings: Object.entries(d.buildings).filter(([k]) => used.has(k)), floors };
  }, [d]);

  if (err) return <div className="loading">Could not load data/dashboard-data.json ({err}). Run <code>npm run extract</code>.</div>;
  if (!d) return <div className="loading">Loading project data…</div>;

  const run = async (kind: 'xlsx' | 'pdf') => {
    setBusy(kind);
    try { await (kind === 'xlsx' ? exportExcel(d, f) : exportPdf(d, f)); } finally { setBusy(null); }
  };
  const tabUsesBuildingFloor = ['overview', 'scope', 'qty'].includes(tab);

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          {d.project.logo && <img src={d.project.logo} alt={d.project.mainContractor ?? 'Company logo'} className="logo" />}
          <div className="title-block">
            <h1>Pharmaceutical Factory Project – {d.project.name}</h1>
            <p>{d.project.location} · Client: {d.project.client} · Tender {d.project.tenderDate} · {d.project.contractType} contract · SAR</p>
          </div>
          <div className="top-actions">
            <button className={`edit-toggle ${editOn ? 'on' : ''}`} onClick={() => setEditOn(!editOn)} title="Edit values directly in every tab">✎ Edit mode: {editOn ? 'On' : 'Off'}</button>
            {countEdits(edits) > 0 && <button className="edited-pill" title="Open the Edit data tab" onClick={() => setTab('edit')}>✎ {countEdits(edits)} edited</button>}
            <button className="btn excel" disabled={!!busy} onClick={() => run('xlsx')}>{busy === 'xlsx' ? 'Preparing…' : '⬇ Excel report'}</button>
            <button className="btn primary" disabled={!!busy} onClick={() => run('pdf')}>{busy === 'pdf' ? 'Preparing…' : '⬇ PDF report'}</button>
          </div>
        </div>
        <nav className="tabs">
          {TABS.filter((t) => t.id !== 'dl' || d.downloads?.length).map((t) => (
            <button key={t.id} className={`tab ${tab === t.id ? 'active' : ''}`} onClick={() => setTab(t.id)}>{t.label}</button>
          ))}
        </nav>
      </header>
      {tab !== 'edit' && <div className="filters">
        <label>Building
          <select value={f.building} onChange={(e) => setF({ ...f, building: e.target.value })} disabled={!tabUsesBuildingFloor}>
            <option value="ALL">All buildings</option>
            {options.buildings.map(([k, v]) => <option key={k} value={k}>{k.length <= 4 && k.startsWith('B') ? `${k} – ` : ''}{v}</option>)}
          </select>
        </label>
        <label>Floor
          <select value={f.floor} onChange={(e) => setF({ ...f, floor: e.target.value })} disabled={!tabUsesBuildingFloor}>
            <option value="ALL">All floors</option>
            {options.floors.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
        </label>
        <label>Discipline
          <select value={f.discipline} onChange={(e) => setF({ ...f, discipline: e.target.value })}>
            <option value="ALL">All disciplines</option>
            {DISCIPLINES.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
        </label>
        {(f.building !== 'ALL' || f.floor !== 'ALL' || f.discipline !== 'ALL') && <button className="btn" onClick={() => setF(ALL)}>Reset</button>}
        <span className="filter-note">
          {tabUsesBuildingFloor
            ? 'BOQs are organised by building; floor is only known where an item description names it ("Not specified" otherwise).'
            : 'This tab is organised by material / risk, so only the discipline filter applies.'}
        </span>
      </div>}
      <EditCtx.Provider value={{ on: editOn, base, edits, setEdits }}>
      <main>
        {editOn && <div className="edit-banner"><b>Edit mode is on.</b> Blue fields can be changed in every tab; changes recalculate all figures and reports, are saved in this browser, and turn red when edited. ↺ undoes one; the Edit data tab lists and resets everything.</div>}
        {d.project.demo && <div className="callout" style={{ marginBottom: 14 }}><b>Sample data.</b> {d.project.demo}</div>}
        {tab === 'overview' && <Overview d={d} f={f} />}
        {tab === 'scope' && <Scope d={d} f={f} />}
        {tab === 'brands' && <Brands d={d} f={f} />}
        {tab === 'risks' && <Risks d={d} f={f} />}
        {tab === 'lead' && <LongLead d={d} f={f} />}
        {tab === 'qty' && <Quantities d={d} f={f} />}
        {tab === 've' && <ValueEng d={d} f={f} />}
        {tab === 'dq' && <DataQuality d={d} />}
        {tab === 'dl' && <Downloads d={d} />}
        {tab === 'edit' && base && <Edit base={base} d={d} edits={edits} setEdits={setEdits} />}
      </main>
      </EditCtx.Provider>
      <div className="footer">Data extracted {d.generatedAt.slice(0, 16).replace('T', ' ')} UTC from the tender workbooks, submission plans, preferred manufacturers list and site plan. Items marked “Data unavailable – for review” are not in the sources.</div>
    </>
  );
}
