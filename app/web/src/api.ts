export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(method: string, url: string, body?: unknown, isForm = false): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "pcm" };
  let payload: BodyInit | undefined;
  if (body !== undefined) {
    if (isForm) payload = body as FormData;
    else {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }
  }
  const res = await fetch(url, { method, headers, body: payload, credentials: "same-origin" });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* not json */
    }
    if (res.status === 401) window.dispatchEvent(new CustomEvent("pcm:unauthorized"));
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : (res.text() as unknown)) as Promise<T>;
}

export const api = {
  get: <T>(url: string) => request<T>("GET", url),
  post: <T>(url: string, body?: unknown) => request<T>("POST", url, body ?? {}),
  patch: <T>(url: string, body: unknown) => request<T>("PATCH", url, body),
  del: <T>(url: string) => request<T>("DELETE", url),
  upload: <T>(url: string, form: FormData) => request<T>("POST", url, form, true),
};

export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}

export type Filters = {
  plot?: string;
  building?: string;
  discipline?: string;
  division?: string;
  doc_type?: string;
  cost_category?: string;
};

export type User = { id: number; email: string; name: string; role: string; permissions: string[]; must_change_password: boolean; active: boolean; last_login?: string };
export type Project = Record<string, any> & { id: number; code: string; name: string; currency: string; buildings: Record<string, string> };
export type Rollup = {
  material: number | null; labour: number | null; equipment: number | null; subcontract: number | null;
  direct_cost: number | null; overhead: number | null; profit: number | null; selling: number | null; manhours: number | null;
  overhead_pct: number | null; profit_margin_pct: number | null; profit_pct_of_cost: number | null; markup_pct: number | null;
  boq_qty: number | null; item_count: number; qty_by_unit: Record<string, number>; share_pct: number | null; lines: number;
  [k: string]: any;
};
export type Dashboard = {
  kpis: Record<string, any>;
  category_totals: Record<string, number | null>;
  by_discipline: Rollup[];
  by_building: Rollup[];
  by_plot: Rollup[];
  by_division: Rollup[];
  programme: any;
  flags: string[];
  options: { plots: string[]; buildings: string[]; disciplines: string[]; divisions: string[]; doc_types: string[]; cost_categories: string[] };
  building_names: Record<string, string>;
};
export type Meta = { doc_types: Record<string, string>; disciplines: string[]; roles: string[]; ai_available: boolean; allowed_extensions: string[]; max_upload_mb: number };
