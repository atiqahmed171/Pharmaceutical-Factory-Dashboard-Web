// All dashboard figures are computed here from the extracted source data.
import type { Bill, DashboardData, Filters, Item, PlanItem } from './types';

export const DISCIPLINES = [
  'General Requirements',
  'Civil & Structural',
  'Architectural',
  'Equipment & Conveying',
  'Electrical',
  'Mechanical',
] as const;

// Categorical slots in fixed order (validated reference palette). Colour follows the discipline.
export const DISCIPLINE_COLORS: Record<string, string> = {
  'Civil & Structural': '#257de0',
  Architectural: '#f47230',
  Electrical: '#00b894',
  Mechanical: '#f2a600',
  'Equipment & Conveying': '#ee7fac',
  'General Requirements': '#008a17',
};
export const discColor = (d: string) => DISCIPLINE_COLORS[d] ?? '#9aa0a6';
/** Mix a hex colour with white; t = 0 keeps the colour, t = 1 is white. */
export function tint(hex: string, t: number) {
  const n = parseInt(hex.slice(1), 16);
  const ch = (s: number) => Math.round(((n >> s) & 255) + (255 - ((n >> s) & 255)) * t);
  return `#${[16, 8, 0].map((s) => ch(s).toString(16).padStart(2, '0')).join('')}`;
}
export const COST_SHADES = { direct: 0, indirect: 0.4, profit: 0.65 };
export const COST_COLORS = { direct: '#257de0', indirect: '#f47230', profit: '#00b894' };
export const STATUS = { good: '#0aac23', warning: '#fbb315', serious: '#f18a59', critical: '#dc3c3d' };

export const DAYS_PER_MONTH = 365 / 12;

export function isFiltered(f: Filters) {
  return f.building !== 'ALL' || f.floor !== 'ALL';
}

export function itemMatches(it: Item, f: Filters) {
  if (f.discipline !== 'ALL' && it.discipline !== f.discipline) return false;
  if (f.building !== 'ALL' && it.building !== f.building) return false;
  if (f.floor !== 'ALL' && (it.floor ?? 'Not specified') !== f.floor) return false;
  return true;
}

export function filteredItems(d: DashboardData, f: Filters) {
  return d.items.filter((i) => itemMatches(i, f));
}

export interface CostRow {
  key: string;
  label: string;
  discipline: string;
  building: string | null;
  direct: number;
  indirect: number;
  profit: number;
  selling: number;
  contingency: number;
  siteEstablishment: number;
  siteOverhead: number;
  officeOverhead: number;
  manhours: number | null;
  basis: 'Cost breakdown' | 'BOQ items';
}

/**
 * Cost rows for the current filters.
 * - No building / floor filter: bill-level figures straight from the CostBreakdown sheet.
 * - Building or floor filter: sums of the matching priced BOQ items. Direct and selling come from
 *   the items; indirect and profit apply the CostBreakdown percentages (uniform for all bills),
 *   so the split stays consistent with the source.
 */
export function costRows(d: DashboardData, f: Filters): CostRow[] {
  const rates = d.costBreakdown.rates['Prem'];
  const bills = d.costBreakdown.bills.filter((b) => f.discipline === 'ALL' || b.discipline === f.discipline);
  if (!isFiltered(f)) {
    return bills.map((b: Bill) => ({
      key: b.key,
      label: b.label,
      discipline: b.discipline,
      building: b.building,
      direct: b.direct ?? 0,
      indirect: b.indirect ?? 0,
      profit: b.profit ?? 0,
      selling: b.selling ?? 0,
      contingency: b.contingency ?? 0,
      siteEstablishment: b.siteEstablishment ?? 0,
      siteOverhead: b.siteOverhead ?? 0,
      officeOverhead: b.officeOverhead ?? 0,
      manhours: b.manhours,
      basis: 'Cost breakdown',
    }));
  }
  const rows: CostRow[] = [];
  for (const b of bills) {
    const its = d.items.filter((i) => i.bill === b.key && itemMatches(i, f));
    if (!its.length) continue;
    const direct = its.reduce((s, i) => s + (i.direct ?? 0), 0);
    const selling = its.reduce((s, i) => s + (i.amount ?? 0), 0);
    const c = (rates.contingency ?? 0) * direct;
    const se = (rates.siteEstablishment ?? 0) * direct;
    const so = (rates.siteOverhead ?? 0) * direct;
    const oo = (rates.officeOverhead ?? 0) * direct;
    const indirect = (rates.indirectTotal ?? 0) * direct;
    const profit = (rates.profit ?? 0) * (direct + indirect);
    // whole bill belongs to the building -> bill man-hours apply; otherwise unknown
    const wholeBill = b.building && f.building === b.building && f.floor === 'ALL';
    rows.push({
      key: b.key, label: b.label, discipline: b.discipline, building: b.building,
      direct, indirect, profit, selling, contingency: c, siteEstablishment: se, siteOverhead: so, officeOverhead: oo,
      manhours: wholeBill ? b.manhours : null,
      basis: 'BOQ items',
    });
  }
  return rows;
}

export function sumBy<T>(rows: T[], fn: (r: T) => number | null | undefined) {
  return rows.reduce((s, r) => s + (fn(r) ?? 0), 0);
}

export interface DisciplineCost {
  discipline: string;
  direct: number;
  indirect: number;
  profit: number;
  selling: number;
  manhours: number | null;
  manhoursComplete: boolean;
  bills: number;
}

export function byDiscipline(rows: CostRow[]): DisciplineCost[] {
  return DISCIPLINES.map((disc) => {
    const r = rows.filter((x) => x.discipline === disc);
    const mh = r.map((x) => x.manhours);
    return {
      discipline: disc,
      direct: sumBy(r, (x) => x.direct),
      indirect: sumBy(r, (x) => x.indirect),
      profit: sumBy(r, (x) => x.profit),
      selling: sumBy(r, (x) => x.selling),
      manhours: mh.some((x) => x != null) ? sumBy(mh, (x) => x) : null,
      manhoursComplete: mh.every((x) => x != null),
      bills: r.length,
    };
  }).filter((x) => x.bills > 0);
}

// ---------------------------------------------------------------- tender adjustments
export interface TadLine {
  id: string;
  bill: string;
  billLabel: string;
  discipline: string;
  building: string;
  floor: string | null;
  code: string;
  description: string;
  unit: string;
  boqQty: number | null;
  adjQty: number;
  measuredQty: number | null;
  rate: number | null;
  amount: number;
  direct: number | null;
  matched: boolean;
}

export function tadLines(d: DashboardData, f: Filters): TadLine[] {
  const out: TadLine[] = [];
  for (const i of d.items) {
    if (i.tadQty == null && i.tadAmount == null) continue;
    if (!itemMatches(i, f)) continue;
    out.push({
      id: i.id, bill: i.bill, billLabel: i.billLabel, discipline: i.discipline, building: i.building, floor: i.floor,
      code: i.code, description: i.fullDescription || i.description, unit: i.unit,
      boqQty: i.qty, adjQty: i.tadQty ?? 0, measuredQty: i.qty != null ? i.qty + (i.tadQty ?? 0) : null,
      rate: i.tadRate ?? i.rate, amount: i.tadAmount ?? 0, direct: i.tadDirect, matched: true,
    });
  }
  for (const t of d.tadUnmatched) {
    if (!itemMatches(t, f)) continue;
    out.push({
      id: `${t.bill}-tad-${t.row}`, bill: t.bill, billLabel: t.billLabel, discipline: t.discipline, building: t.building,
      floor: t.floor, code: t.code, description: t.fullDescription || t.description, unit: t.unit,
      boqQty: null, adjQty: t.qty ?? 0, measuredQty: null, rate: t.rate, amount: t.amount ?? 0, direct: t.direct,
      matched: false,
    });
  }
  return out.filter((l) => l.adjQty !== 0 || l.amount !== 0);
}

export function tadTotals(lines: TadLine[]) {
  const additions = sumBy(lines.filter((l) => l.amount > 0), (l) => l.amount);
  const omissions = sumBy(lines.filter((l) => l.amount < 0), (l) => l.amount);
  return { additions, omissions, net: additions + omissions, count: lines.length };
}

// ---------------------------------------------------------------- programme
export function programme(d: DashboardData) {
  const m = /([\d.]+)\s*MONTH/i.exec(d.programme.estimatedText);
  const months = m ? parseFloat(m[1]) : null;
  const estDays = months != null ? Math.round(months * DAYS_PER_MONTH) : null;
  const spec = d.programme.specifiedDays;
  const start = parseDate(d.programme.anticipatedStart);
  return {
    specDays: spec,
    months,
    estDays,
    variance: estDays != null ? estDays - spec : null,
    start,
    specFinish: start ? addDays(start, spec) : null,
    estFinish: start && estDays != null ? addDays(start, estDays) : null,
  };
}

export function parseDate(s: string | null | undefined): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s ?? '');
  return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
}
export function addDays(dt: Date, n: number) {
  const r = new Date(dt);
  r.setDate(r.getDate() + n);
  return r;
}
export const fmtDate = (dt: Date | null) => (dt ? dt.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '–');
export const isApproved = (s: string | null) => s === 'A' || s === 'B';
export const hasFlag = (d: DashboardData, item: string) => d.dataFlags.some((f) => f.item === item);

/** Latest order date: required-on-site day minus maximum lead time, counted from the start date. */
export function orderBy(d: DashboardData, p: PlanItem) {
  const start = parseDate(d.programme.anticipatedStart);
  if (!start || p.requiredOnSiteDay == null || p.leadMaxWeeks == null) return null;
  return addDays(start, p.requiredOnSiteDay - Math.round(p.leadMaxWeeks * 7));
}

// ---------------------------------------------------------------- long lead
export function leadClass(p: PlanItem) {
  const w = p.leadMaxWeeks;
  if (w == null) return 'Unknown';
  if (w >= 12) return 'Critical';
  if (w >= 8) return 'High';
  if (w >= 4) return 'Medium';
  return 'Low';
}

// ---------------------------------------------------------------- keyword value helper
export function valueOf(d: DashboardData, bills: string[] | null, pattern: RegExp) {
  const its = d.items.filter(
    (i) => (!bills || bills.includes(i.bill)) && pattern.test(`${i.section} ${i.group} ${i.description}`),
  );
  return { value: sumBy(its, (i) => i.amount), count: its.length };
}

// ---------------------------------------------------------------- risk register
export interface Risk {
  id: string;
  category: 'Commercial' | 'Technical' | 'Contractual';
  severity: 'Critical' | 'High' | 'Medium';
  item: string;
  reason: string;
  costImpact: number | null;
  impactBasis: string;
  action: string;
  source: string;
  discipline: string;
}

export function riskRegister(d: DashboardData): Risk[] {
  return applyRiskImpacts(d, baseRisks(d));
}

function baseRisks(d: DashboardData): Risk[] {
  const risks: Risk[] = [];
  const gt = d.costBreakdown.summary.grandTotal;
  const allTad = tadTotals(tadLines(d, { building: 'ALL', floor: 'ALL', discipline: 'ALL' }));
  const tag = (n: number) => d.priceTags.find((t) => t.no === n)?.text ?? '';
  const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

  risks.push({
    id: 'C-01', category: 'Commercial', severity: 'Critical', discipline: 'All',
    item: 'Net tender adjustment (remeasurement)',
    reason: `Remeasured quantities reduce the tender by SAR ${fmt(allTad.net)} (${pct(allTad.net / gt.selling)} of selling price). Additions SAR ${fmt(allTad.additions)}, omissions SAR ${fmt(allTad.omissions)}.`,
    costImpact: allTad.net, impactBasis: 'Sum of tender adjustment sheets (selling)',
    action: 'Agree the remeasured quantities with the client/QS before contract signature; confirm whether the tender sum or the remeasured sum is the contract basis.',
    source: 'x.Bill - TAD Summary and Tender Adjustment sheets',
  });
  // bills with large adjustment ratios
  for (const b of d.costBreakdown.bills) {
    const t = d.tadSummary.byBill[b.key];
    if (t == null || !b.selling) continue;
    const r = t / b.selling;
    if (Math.abs(r) >= 0.1) {
      risks.push({
        id: `C-Q-${b.key}`, category: 'Commercial', severity: Math.abs(r) >= 0.2 ? 'High' : 'Medium', discipline: b.discipline,
        item: `${b.label}: BOQ quantity variance`,
        reason: `Tender adjustment is ${pct(r)} of the bill (SAR ${fmt(t)} on SAR ${fmt(b.selling)}). BOQ quantities differ materially from measured quantities.`,
        costImpact: t, impactBasis: 'TAD Summary (selling)',
        action: r < 0 ? 'Verify measurement against IFC drawings; protect margin if the client holds the BOQ quantities.' : 'Confirm the additional quantities are instructed / recoverable as a variation.',
        source: 'x.Bill - TAD Summary',
      });
    }
  }
  const bsTotal = Object.values(d.billSummary).reduce<number>((s, v) => s + (v ?? 0), 0);
  const bsErr = Object.entries(d.billSummary).filter(([, v]) => v == null).map(([k]) => k);
  risks.push({
    id: 'C-02', category: 'Commercial', severity: 'High', discipline: 'All',
    item: 'Errors in the BILL SUMMARY sheet',
    reason: `BILL SUMMARY shows formula errors for ${bsErr.join(', ') || 'none'} and SAR 0 for Electrical - Refrigeration Building. Readable summary total SAR ${fmt(bsTotal)} vs CostBreakdown SAR ${fmt(gt.selling)}.`,
    costImpact: gt.selling - bsTotal, impactBasis: 'CostBreakdown selling minus readable BILL SUMMARY values',
    action: 'Fix the #VALUE! formula (Mechanical Utility, item 15.7.4 "Removed and included in equipment") and the Refrigeration electrical link before issuing the tender summary.',
    source: 'x.Bill - BILL SUMMARY, CostBreakdown',
  });
  risks.push({
    id: 'C-03', category: 'Commercial', severity: 'Medium', discipline: 'All',
    item: 'Built-up area basis',
    reason: `Selling rate SAR ${fmt(gt.rateSellingPerM2)}/m2 uses ${fmt(d.costBreakdown.summary.builtUpArea ?? 0)} m2; the site plan built-up area is ${fmt(d.site.builtUpArea)} m2. Benchmarking per m2 changes by a factor of ${((d.costBreakdown.summary.builtUpArea ?? 0) / d.site.builtUpArea).toFixed(2)}.`,
    costImpact: null, impactBasis: 'No cost impact; affects rate benchmarking',
    action: `Confirm whether ${fmt(d.costBreakdown.summary.builtUpArea ?? 0)} m2 is gross floor area (all floors) and state the basis in the tender.`,
    source: 'CostBreakdown (BUILD UP AREA); AR-A1-010 Land Utility Schedule',
  });
  risks.push({
    id: 'C-04', category: 'Commercial', severity: 'Medium', discipline: 'All',
    item: 'Contingency allowance',
    reason: `Contingency is ${pct(d.costBreakdown.rates['Prem'].contingency ?? 0)} of direct cost (SAR ${fmt(sumBy(d.costBreakdown.bills, (b) => b.contingency))}) on a remeasured contract with exclusions and open design items.`,
    costImpact: sumBy(d.costBreakdown.bills, (b) => b.contingency), impactBasis: 'Contingency carried in CostBreakdown',
    action: 'Review contingency against the risk items in this register before final pricing.',
    source: 'x.Bill - CostBreakdown',
  });
  const exclusions: [number, string, string, string][] = [
    [5, 'Solar PV system excluded', 'Electrical', 'Confirm in the tender letter that only provisions (630A MCCBs, sleeves) are included; price the full system as an option if the client requests it.'],
    [6, 'Public address system excluded', 'Electrical', 'Request the missing PA design data via RFI and price it, or state the exclusion clearly in the tender qualifications.'],
    [8, 'Busway system excluded', 'Electrical', 'Keep the RFI response on file and list the exclusion in the qualifications.'],
  ];
  for (const [n, title, disc, action] of exclusions) {
    risks.push({
      id: `T-EX-${n}`, category: 'Technical', severity: 'High', discipline: disc, item: title,
      reason: tag(n), costImpact: null, impactBasis: 'Not priced in the sources - data unavailable, for review', action,
      source: `x.Bill - Price tags & assumptions #${n}`,
    });
  }
  const ats = valueOf(d, null, /\bATS\b|automatic transfer/i);
  risks.push({
    id: 'T-01', category: 'Technical', severity: 'High', discipline: 'Electrical', item: 'ATS priced as non-UL listed',
    reason: tag(7), costImpact: ats.count ? ats.value : null,
    impactBasis: ats.count ? `Value of ${ats.count} ATS item(s) in the BOQ (exposure, not a cost delta)` : 'Data unavailable - for review',
    action: 'Check the specification for UL listing; if required, obtain a UL price and qualify the tender.',
    source: 'x.Bill - Price tags & assumptions #7',
  });
  const cctv = valueOf(d, null, /cctv|camera/i);
  const chinese = d.brandComparison.filter((b) => b.manufacturerResults.some((m) => m.chineseOrigin));
  const chineseNames = [...new Set(chinese.flatMap((c) => c.manufacturerResults.filter((m) => m.chineseOrigin).map((m) => m.manufacturer)))].join(', ');
  if (chinese.length) {
    risks.push({
      id: 'T-02', category: 'Technical', severity: 'High', discipline: 'Electrical',
      item: `Chinese-origin brand proposed (${chinese.map((c) => `${c.ref} ${c.material}`).join('; ')})`,
      reason: `The preferred list note says no Chinese-origin manufacturer will be accepted, yet ${chineseNames} appear(s) in the submission plan${chinese.some((c) => c.manufacturerResults.some((m) => m.chineseOrigin && m.status === 'Compliant')) ? ' and in the preferred list itself' : ''}. The statements conflict.`,
      costImpact: cctv.count ? cctv.value : null, impactBasis: cctv.count ? `Value of ${cctv.count} CCTV/camera item(s) (exposure)` : 'Data unavailable - for review',
      action: `Raise an RFI to confirm whether ${chineseNames} is acceptable; base the submittal on a non-Chinese listed alternative if not.`,
      source: 'Preferred manufacturers list (note + ELEC-12); Electrical submission plan EL.23',
    });
  }
  const shoring = valueOf(d, null, /shoring/i);
  risks.push({
    id: 'T-03', category: 'Technical', severity: 'High', discipline: 'Civil & Structural', item: 'Excavation support assumptions',
    reason: `${tag(11)} ${tag(12)}`, costImpact: shoring.count ? shoring.value : null,
    impactBasis: shoring.count ? 'Value of the BOQ shoring item (exposure)' : 'Data unavailable - for review',
    action: 'Get the geotechnical engineer to confirm open-cut for the Main Building and design the Admin Building shoring before award.',
    source: 'x.Bill - Price tags & assumptions #11-13; Div 2',
  });
  const n2 = valueOf(d, null, /nitrogen/i);
  risks.push({
    id: 'T-04', category: 'Technical', severity: 'Medium', discipline: 'Mechanical', item: 'Nitrogen generator without dedicated compressor',
    reason: tag(10), costImpact: n2.count ? n2.value : null, impactBasis: n2.count ? `Value of ${n2.count} nitrogen item(s) (exposure)` : 'Data unavailable - for review',
    action: 'Confirm the central compressed-air plant capacity covers the nitrogen generator.',
    source: 'x.Bill - Price tags & assumptions #10',
  });
  const dev = d.brandComparison.filter((b) => b.status === 'Deviation');
  const partial = d.brandComparison.filter((b) => b.status.startsWith('Partial'));
  risks.push({
    id: 'T-05', category: 'Technical', severity: 'High', discipline: 'All',
    item: 'Proposed brands outside the preferred list',
    reason: `${dev.length} submittal items propose only non-listed manufacturers and ${partial.length} include a non-listed alternative. Each needs consultant approval and may be rejected.`,
    costImpact: null, impactBasis: 'Price difference between listed and proposed brands is not in the sources - for review',
    action: 'Prioritise approvals for long-lead deviations (MV switchgear, RMU, BMS, VRF) and keep a listed fallback quote.',
    source: 'Submission plans vs preferred manufacturers list',
  });
  const ss = valueOf(d, d.costBreakdown.bills.filter((b) => b.discipline === 'Mechanical').map((b) => b.key), /s\.?s\.?\s?3(04|16)|stainless/i);
  risks.push({
    id: 'T-06', category: 'Technical', severity: 'Medium', discipline: 'Mechanical', item: 'Stainless steel piping with orbital welding',
    reason: 'All project pipes are seamless Sch 40 SS304L/SS316L with automatic orbital argon TIG welding (BOQ general note 16). Specialist welders and QA are required; proposed pipe origin deviates from "made in Italy".',
    costImpact: ss.count ? ss.value : null, impactBasis: `Value of ${ss.count} stainless-steel items in the mechanical bills (exposure)`,
    action: 'Pre-qualify orbital welding subcontractor early; submit pipe origin deviation with mill certificates.',
    source: 'Mechanical BOQ general note 16; preferred list MECH-45; submission plan ME.15',
  });
  risks.push({
    id: 'K-01', category: 'Contractual', severity: 'High', discipline: 'All', item: 'Remeasured contract - missing items as PO',
    reason: tag(1), costImpact: null, impactBasis: 'Not quantifiable from the sources',
    action: 'Make sure the contract states how unpriced items are valued (PO / daywork rates).',
    source: 'x.Bill - Price tags & assumptions #1; CostBreakdown contract type',
  });
  risks.push({
    id: 'K-02', category: 'Contractual', severity: 'High', discipline: 'All', item: 'Start date and programme not fixed',
    reason: `Anticipated start date is "${d.programme.anticipatedStart}". The estimate is priced for ${d.programme.estimatedText.toLowerCase()} against a 375-day specified duration.`,
    costImpact: null, impactBasis: 'Data unavailable - for review',
    action: 'Fix the commencement date and issue a baseline programme with procurement milestones.',
    source: 'x.Bill - CostBreakdown',
  });
  const plans = d.submissionPlans.items;
  const critical = plans.filter((p) => (p.leadMaxWeeks ?? 0) >= 12);
  risks.push({
    id: 'K-03', category: 'Contractual', severity: 'High', discipline: 'All', item: 'No material submittals approved yet',
    reason: `${plans.filter((p) => isApproved(p.approvalStatus)).length} of ${plans.length} material submittals are approved. ${critical.length} items have lead times of 12 weeks or more.`,
    costImpact: null, impactBasis: 'Programme risk - delay cost not in the sources',
    action: 'Submit long-lead items in the first month; track approvals weekly.',
    source: 'Electrical and mechanical submission plans',
  });
  risks.push({
    id: 'K-04', category: 'Contractual', severity: 'Medium', discipline: 'All', item: 'Client may select any listed brand',
    reason: d.specNotes.find((n) => n.startsWith('Client')) ?? '',
    costImpact: null, impactBasis: 'Price exposure if the client picks a dearer listed brand - not quantifiable',
    action: 'Qualify the tender that prices are based on the proposed brands.',
    source: 'Preferred manufacturers list',
  });
  risks.push({
    id: 'K-05', category: 'Contractual', severity: 'Medium', discipline: 'Mechanical', item: 'Mechanical man-hours not estimated',
    reason: `The CostBreakdown man-hour summary covers Div 1-14 and Electrical only. Mechanical work (SAR ${fmt(sumBy(d.costBreakdown.bills.filter((b) => b.discipline === 'Mechanical'), (b) => b.direct) / 1e6, 1)}M direct) has no man-hour figure.`,
    costImpact: null, impactBasis: 'Data unavailable - for review',
    action: 'Add mechanical man-hours to the cost breakdown before resource planning.',
    source: 'x.Bill - CostBreakdown row 5',
  });
  return risks;
}

export function applyRiskImpacts(d: DashboardData, risks: Risk[]): Risk[] {
  return risks.map((r) => {
    const o = d.riskImpacts?.[r.id];
    const x = o ? { ...r, costImpact: o.value, impactBasis: o.basis } : r;
    const e = d.riskOverrides?.[r.id];
    if (!e) return x;
    return { ...x, ...(e.severity && { severity: e.severity as Risk['severity'] }), ...(e.action != null && { action: e.action }),
      ...(e.costImpact != null && { costImpact: e.costImpact, impactBasis: 'Edited on the dashboard' }) };
  });
}

export function fmt(v: number | null | undefined, digits = 0) {
  if (v == null || Number.isNaN(v)) return '–';
  return v.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits });
}
