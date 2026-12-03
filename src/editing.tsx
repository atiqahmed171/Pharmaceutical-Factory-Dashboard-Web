// Inline editing: an Edit mode switch and an editable cell used across the tabs.
import { createContext, useContext, useMemo, type ReactNode } from 'react';
import { riskRegister } from './calc';
import { setEditField, type Coll, type Edits } from './edits';
import type { DashboardData } from './types';

type Ctx = { on: boolean; base: DashboardData | null; edits: Edits; setEdits: (e: Edits) => void };
export const EditCtx = createContext<Ctx>({ on: false, base: null, edits: {}, setEdits: () => {} });

function useOriginals(base: DashboardData | null) {
  return useMemo(() => {
    if (!base) return null;
    const by = <T,>(rows: T[], k: (r: T) => string) => new Map(rows.map((r) => [k(r), r as unknown as Record<string, unknown>]));
    const notes = new Map<string, Record<string, unknown>>([
      ...base.priceTags.map((t) => [`PT-${t.no}`, { text: t.text }] as const),
      ...base.generalNotes.map((t) => [`GN-${t.no}`, { text: t.text }] as const),
    ]);
    return {
      project: new Map([['', base.project as unknown as Record<string, unknown>]]),
      bills: by(base.costBreakdown.bills, (b) => b.key),
      plan: by(base.submissionPlans.items, (p) => p.ref),
      ve: by(base.valueEngineering, (v) => v.id),
      items: by(base.items, (i) => i.id),
      brands: by(base.brandComparison, (b) => b.ref),
      risks: by(riskRegister(base), (r) => r.id),
      notes,
    } as Record<Coll, Map<string, Record<string, unknown>>>;
  }, [base]);
}

export function useEditing() {
  const c = useContext(EditCtx);
  const originals = useOriginals(c.base);
  const original = (coll: Coll, id: string, field: string) => originals?.[coll].get(coll === 'project' ? '' : id)?.[field];
  const isEdited = (coll: Coll, id: string, field: string) => {
    if (coll === 'project') return c.edits.project?.[field] != null;
    return ((c.edits[coll] as Record<string, Record<string, unknown>> | undefined)?.[id]?.[field]) !== undefined;
  };
  const set = (coll: Coll, id: string, field: string, value: unknown) => c.setEdits(setEditField(c.edits, coll, id, field, value, original(coll, id, field)));
  return { ...c, original, isEdited, set };
}

type CellProps = {
  coll: Coll; id: string; field: string; value: string | number | null | undefined;
  kind?: 'num' | 'text' | 'area' | 'select'; options?: [string, string][]; width?: number; children?: ReactNode;
};

/** Shows `children` (or the value) normally; in Edit mode, an input that writes an edit. */
export function EC({ coll, id, field, value, kind = 'text', options, width, children }: CellProps) {
  const { on, isEdited, set } = useEditing();
  if (!on) return <>{children ?? value ?? '–'}</>;
  const edited = isEdited(coll, id, field);
  const commit = (raw: string) => set(coll, id, field, kind === 'num' ? (raw.trim() === '' ? undefined : Number(raw)) : raw);
  const reset = edited && <button className="revert" title="Undo this edit" onClick={() => set(coll, id, field, undefined)}>↺</button>;
  const key = String(value ?? '');
  const enter = (e: React.KeyboardEvent<HTMLInputElement>) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); };
  return (
    <span className={`edit-field inline ${edited ? 'edited' : ''}`} onClick={(e) => e.stopPropagation()}>
      {kind === 'select' ? (
        <select value={key} onChange={(e) => commit(e.target.value)}>
          {!options?.some(([v]) => v === key) && <option value={key}>{key || '–'}</option>}
          {options?.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      ) : kind === 'area' ? (
        <textarea key={key} defaultValue={key} rows={2} style={{ width: width ?? '100%' }} onBlur={(e) => commit(e.target.value)} />
      ) : (
        <input key={key} type={kind === 'num' ? 'number' : 'text'} step="any" defaultValue={kind === 'num' && typeof value === 'number' ? String(Math.round(value * 10000) / 10000) : key}
          style={{ width: width ?? (kind === 'num' ? 120 : 200) }} onBlur={(e) => commit(e.target.value)} onKeyDown={enter} />
      )}
      {reset}
    </span>
  );
}
