// User edits to the dashboard data, kept in the browser (localStorage) and applied on top of the source data.
import type { Bill, DashboardData, Rates } from './types';

export type RateKey = 'contingency' | 'siteEstablishment' | 'siteOverhead' | 'officeOverhead' | 'profit';
export interface Edits {
  project?: Record<string, string>;
  programme?: { specifiedDays?: number; estimatedMonths?: number; anticipatedStart?: string };
  rates?: Partial<Record<RateKey, number>>;
  bills?: Record<string, { direct?: number; manhours?: number }>;
  plan?: Record<string, { approvalStatus?: string; leadMinWeeks?: number; leadMaxWeeks?: number }>;
  ve?: Record<string, { estimatedSaving?: number }>;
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
  return n(e.project) + n(e.programme) + n(e.rates) + n(e.bills) + n(e.plan) + n(e.ve);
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
  const ratesEdited = !!(e.rates && Object.keys(e.rates).length);
  if (ratesEdited || e.bills) {
    const rates: Record<string, Rates> = {};
    for (const [k, r] of Object.entries(base.costBreakdown.rates)) {
      const nr = { ...r, ...e.rates };
      nr.indirectTotal = (nr.contingency ?? 0) + (nr.siteEstablishment ?? 0) + (nr.siteOverhead ?? 0) + (nr.officeOverhead ?? 0);
      rates[k] = nr;
    }
    const bills = base.costBreakdown.bills.map((b) => {
      const be = e.bills?.[b.key];
      if (!ratesEdited && !be) return b;
      const nb = { ...b, ...(be?.direct != null && { direct: be.direct }), ...(be?.manhours != null && { manhours: be.manhours }) };
      return ratesEdited || be?.direct != null ? recomputeBill(nb, rates.Prem ?? Object.values(rates)[0]) : nb;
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
  if (e.ve) d.valueEngineering = base.valueEngineering.map((v) => (e.ve?.[v.id] ? { ...v, ...e.ve[v.id], savingBasis: 'Edited on the dashboard' } : v));
  return d;
}
