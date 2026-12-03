// User edits to the dashboard data, kept in the browser (localStorage) and applied on top of the source data.
import type { Bill, DashboardData, Rates } from './types';

export type RateKey = 'contingency' | 'siteEstablishment' | 'siteOverhead' | 'officeOverhead' | 'profit';
export interface Edits {
  project?: Record<string, string>;
  programme?: { specifiedDays?: number; estimatedMonths?: number; anticipatedStart?: string };
  rates?: Partial<Record<RateKey, number>>;
  bills?: Record<string, { direct?: number; manhours?: number }>;
  plan?: Record<string, { approvalStatus?: string; leadMinWeeks?: number; leadMaxWeeks?: number }>;
  ve?: Record<string, { estimatedSaving?: number; recommendation?: string; proposed?: string }>;
  items?: Record<string, { qty?: number; rate?: number; tadQty?: number }>;
  brands?: Record<string, { status?: string; proposed?: string; supplier?: string; approval?: string }>;
  risks?: Record<string, { severity?: string; costImpact?: number; action?: string }>;
  notes?: Record<string, { text?: string }>;
}

export const EDITABLE_PROJECT_FIELDS: [string, string][] = [
  ['name', 'Project name'], ['client', 'Client'], ['location', 'Location'], ['mainContractor', 'Main contractor'],
  ['consultant', 'Consultant'], ['projectManagement', 'Project management'], ['tenderDate', 'Tender date'], ['contractType', 'Contract type'],
];

const storeKey = (d: DashboardData) => `dashboard-edits:${d.project.name ?? 'project'}:${d.generatedAt}`;

export function loadEdits(d: DashboardData): Edits {
  try { return JSON.parse(localStorage.getItem(storeKey(d)) ?? '{}') as Edits; } catch { return {}; }
}
export function saveEdits(d: DashboardData, e: Edits) {
  try {
    if (countEdits(e)) localStorage.setItem(storeKey(d), JSON.stringify(e));
    else localStorage.removeItem(storeKey(d));
  } catch { /* storage unavailable: edits last for this visit only */ }
}

export function countEdits(e: Edits) {
  const n = (o?: object) => (o ? Object.values(o).reduce((s: number, v) => s + (v && typeof v === 'object' ? Object.keys(v).length : 1), 0) : 0);
  return n(e.project) + n(e.programme) + n(e.rates) + n(e.bills) + n(e.plan) + n(e.ve) + n(e.items) + n(e.brands) + n(e.risks) + n(e.notes);
}

function recomputeBill(b: Bill, r: Rates): Bill {
  const c = b.direct * (r.contingency ?? 0), se = b.direct * (r.siteEstablishment ?? 0);
  const so = b.direct * (r.siteOverhead ?? 0), oo = b.direct * (r.officeOverhead ?? 0);
  const indirect = c + se + so + oo, dpi = b.direct + indirect, profit = dpi * (r.profit ?? 0), selling = dpi + profit;
  return { ...b, contingency: c, siteEstablishment: se, siteOverhead: so, officeOverhead: oo, indirect, directPlusIndirect: dpi, profit, selling, markup: b.direct ? selling / b.direct - 1 : null };
}

/** The source data with the user's edits applied; unedited parts are returned as they are. */
export function applyEdits(base: DashboardData, e: Edits): DashboardData {
  if (!countEdits(e)) return base;
  const d: DashboardData = { ...base };
  if (e.project) d.project = { ...base.project, ...e.project };
  if (e.programme) {
    const p = e.programme;
    d.programme = {
      ...base.programme,
      ...(p.specifiedDays != null && { specifiedDays: p.specifiedDays, specifiedSource: 'Edited on the dashboard' }),
      ...(p.estimatedMonths != null && { estimatedText: `${p.estimatedMonths} MONTHS`, estimatedSource: 'Edited on the dashboard' }),
      ...(p.anticipatedStart != null && { anticipatedStart: p.anticipatedStart }),
    };
  }
  // BOQ item edits: recompute amounts and carry the change in direct cost to the item's bill
  const billDelta: Record<string, number> = {};
  if (e.items) {
    d.items = base.items.map((i) => {
      const ie = e.items?.[i.id];
      if (!ie) return i;
      const qty = ie.qty ?? i.qty, rate = ie.rate ?? i.rate, tadQty = ie.tadQty ?? i.tadQty;
      const dr = i.directRate ?? (i.direct != null && i.qty ? i.direct / i.qty : null);
      const ni = { ...i, qty, rate, tadQty };
      if (ie.qty != null || ie.rate != null) {
        ni.amount = qty != null && rate != null ? qty * rate : i.amount;
        if (dr != null && qty != null) ni.direct = qty * dr;
        billDelta[i.bill] = (billDelta[i.bill] ?? 0) + ((ni.direct ?? 0) - (i.direct ?? 0));
      }
      if (ie.tadQty != null || ie.rate != null) {
        const tr = ie.rate ?? i.tadRate ?? i.rate;
        ni.tadAmount = tadQty != null && tr != null ? tadQty * tr : i.tadAmount;
        if (ie.rate != null) ni.tadRate = ie.rate;
        if (dr != null && tadQty != null) ni.tadDirect = tadQty * dr;
        ni.hasTad = true;
      }
      return ni;
    });
  }
  const ratesEdited = !!(e.rates && Object.keys(e.rates).length);
  if (ratesEdited || e.bills || Object.keys(billDelta).length) {
    const rates: Record<string, Rates> = {};
    for (const [k, r] of Object.entries(base.costBreakdown.rates)) {
      const nr = { ...r, ...e.rates };
      nr.indirectTotal = (nr.contingency ?? 0) + (nr.siteEstablishment ?? 0) + (nr.siteOverhead ?? 0) + (nr.officeOverhead ?? 0);
      rates[k] = nr;
    }
    const bills = base.costBreakdown.bills.map((b) => {
      const be = e.bills?.[b.key];
      const delta = billDelta[b.key] ?? 0;
      if (!ratesEdited && !be && !delta) return b;
      const direct = be?.direct ?? b.direct + delta;
      const nb = { ...b, direct, ...(be?.manhours != null && { manhours: be.manhours }) };
      return ratesEdited || be?.direct != null || delta ? recomputeBill(nb, rates.Prem ?? Object.values(rates)[0]) : nb;
    });
    d.costBreakdown = { ...base.costBreakdown, rates: ratesEdited ? rates : base.costBreakdown.rates, bills };
  }
  if (e.plan) {
    d.submissionPlans = {
      ...base.submissionPlans,
      items: base.submissionPlans.items.map((p) => {
        const pe = e.plan?.[p.ref];
        if (!pe) return p;
        const np = { ...p, ...pe };
        if (pe.leadMinWeeks != null || pe.leadMaxWeeks != null) np.leadTimeText = `${np.leadMinWeeks ?? '?'}–${np.leadMaxWeeks ?? '?'} weeks`;
        return np;
      }),
    };
  }
  if (e.ve) d.valueEngineering = base.valueEngineering.map((v) => (e.ve?.[v.id] ? { ...v, ...e.ve[v.id], ...(e.ve[v.id].estimatedSaving != null && { savingBasis: 'Edited on the dashboard' }) } : v));
  if (e.brands) d.brandComparison = base.brandComparison.map((b) => {
    const be = e.brands?.[b.ref];
    if (!be) return b;
    const nb = { ...b, ...be };
    if (be.proposed != null) nb.manufacturerResults = be.proposed.split(/[,;/\n]+/).map((m) => m.trim()).filter(Boolean)
      .map((m) => b.manufacturerResults.find((x) => x.manufacturer.toLowerCase() === m.toLowerCase()) ?? { manufacturer: m, status: 'Not checked', chineseOrigin: false });
    return nb;
  });
  if (e.risks) d.riskOverrides = e.risks;
  if (e.notes) {
    d.priceTags = base.priceTags.map((t) => ({ ...t, text: e.notes?.[`PT-${t.no}`]?.text ?? t.text }));
    d.generalNotes = base.generalNotes.map((t) => ({ ...t, text: e.notes?.[`GN-${t.no}`]?.text ?? t.text }));
  }
  return d;
}

export type Coll = 'project' | 'bills' | 'plan' | 've' | 'items' | 'brands' | 'risks' | 'notes';

/** Set or clear one edited field; a value equal to the source value (or blank) clears the edit. */
export function setEditField(edits: Edits, coll: Coll, id: string, field: string, value: unknown, original: unknown): Edits {
  const clear = value === undefined || value === '' || value === original || (typeof value === 'number' && !Number.isFinite(value));
  if (coll === 'project') {
    const p = { ...(edits.project ?? {}) };
    if (clear) delete p[field]; else p[field] = String(value);
    return { ...edits, project: Object.keys(p).length ? p : undefined };
  }
  const all = { ...((edits[coll] ?? {}) as Record<string, Record<string, unknown>>) };
  const row = { ...(all[id] ?? {}) };
  if (clear) delete row[field]; else row[field] = value;
  if (Object.keys(row).length) all[id] = row; else delete all[id];
  return { ...edits, [coll]: Object.keys(all).length ? all : undefined };
}
