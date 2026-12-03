export interface Bill {
  key: string;
  label: string;
  sourceLabel: string;
  discipline: string;
  building: string | null;
  direct: number;
  contingency: number | null;
  siteEstablishment: number | null;
  siteOverhead: number | null;
  officeOverhead: number | null;
  indirect: number | null;
  directPlusIndirect: number | null;
  profit: number | null;
  selling: number | null;
  markup: number | null;
  rccAmount: number | null;
  rccDifference: number | null;
  manhours: number | null;
}

export interface Item {
  id: string;
  row: number;
  code: string;
  section: string;
  group: string;
  description: string;
  fullDescription: string;
  unit: string;
  qty: number | null;
  rate: number | null;
  amount: number | null;
  direct: number | null;
  directRate: number | null;
  bill: string;
  billLabel: string;
  discipline: string;
  building: string;
  floor: string | null;
  sheet: string;
  tadQty: number | null;
  tadAmount: number | null;
  tadDirect: number | null;
  tadRate?: number | null;
  hasTad: boolean;
}

export interface Rates {
  contingency: number | null;
  siteEstablishment: number | null;
  siteOverhead: number | null;
  officeOverhead: number | null;
  indirectTotal: number | null;
  profit: number | null;
}

export interface PlanItem {
  ref: string;
  discipline: string;
  system: string;
  material: string;
  manufacturers: string[];
  manufacturerText: string;
  supplier: string;
  asSpecified: string | null;
  longShort: string | null;
  leadTimeText: string | null;
  leadMinWeeks: number | null;
  leadMaxWeeks: number | null;
  submissionPlanned: string | null;
  approvalStatus: string | null;
  source: string;
  requiredOnSiteDay?: number | null;
}

export interface BrandRow {
  ref: string;
  discipline: string;
  system: string;
  material: string;
  specifiedItems: string[];
  specified: string | null;
  proposed: string;
  supplier: string;
  manufacturerResults: { manufacturer: string; status: string; chineseOrigin: boolean }[];
  status: string;
  approval: string;
  planSaysAsSpecified: string | null;
  source: string;
  leadTimeText: string | null;
}

export interface VERow {
  id: string;
  discipline: string;
  title: string;
  original: string;
  proposed: string;
  implications: string;
  recommendation: string;
  source: string;
  linkedItems: string[];
  valueAtStake: number | null;
  directAtStake: number | null;
  estimatedSaving: number | null;
  savingBasis?: string;
}

export interface DataFlag {
  area: string;
  item: string;
  detail: string;
  severity: 'review' | 'high';
}

export interface Recon {
  bill: string;
  label: string;
  itemsParsed: number;
  itemSelling: number | null;
  itemDirect: number | null;
  billSummarySelling: number | null;
  costBreakdownSelling: number | null;
  costBreakdownDirect: number | null;
  tadItemSelling: number | null;
  tadSummarySelling: number | null;
}

export interface DashboardData {
  generatedAt: string;
  project: Record<string, string | null>;
  buildings: Record<string, string>;
  costBreakdown: {
    bills: Bill[];
    rates: Record<string, Rates>;
    summary: {
      totalManhours: number | null;
      averageLabourRate: number | null;
      labourCost: number | null;
      materialCost: number | null;
      equipmentCost: number | null;
      subcontractCost: number | null;
      projectDuration: string;
      anticipatedStart: string;
      numberOfFloors: number | null;
      contractType: string;
      builtUpArea: number | null;
      grandTotal: { direct: number; indirect: number; profit: number; selling: number; markup: number; rateSellingPerM2: number };
    };
  };
  billSummary: Record<string, number | null>;
  tadSummary: { byBill: Record<string, number | null>; total: number | null };
  reconciliation: Recon[];
  items: Item[];
  tadUnmatched: Item[];
  programme: {
    specifiedDays: number;
    specifiedSource: string;
    estimatedText: string;
    estimatedSource: string;
    anticipatedStart: string;
  };
  site: {
    source: string;
    totalLotArea: number;
    builtUpArea: number;
    landUse: { name: string; area: number; pct: number }[];
    functionalAreas: { name: string; area: number; pctOfBuilt: number; height: string | null }[];
    setbacks: Record<string, { length: number; setback: number }>;
    buildingsOnPlan: { no: number; code: string; name: string }[];
    offices: number | null;
    floorsByBuilding?: Record<string, string[]>;
  };
  priceTags: { no: number; text: string }[];
  generalNotes: { no: number; text: string }[];
  submissionPlans: {
    items: PlanItem[];
    mechanicalMeta: { updatedOn: string; pending: number; total: number; approved: number };
    electricalMeta: { updatedOn: string; pending: number; total: number; approved: number };
  };
  specifiedBrands: { category: string; no: number; key: string; material: string; manufacturersText: string }[];
  specNotes: string[];
  brandComparison: BrandRow[];
  valueEngineering: VERow[];
  dataFlags: DataFlag[];
  riskImpacts?: Record<string, { value: number; basis: string }>;
  riskOverrides?: Record<string, { severity?: string; costImpact?: number; action?: string }>;
  downloads?: { kind: 'video' | 'pdf'; title: string; file: string; note: string }[];
  sources: { file: string; used: string }[];
}

export interface Filters {
  building: string; // 'ALL' or building code
  floor: string; // 'ALL' or floor name
  discipline: string; // 'ALL' or discipline name
}
