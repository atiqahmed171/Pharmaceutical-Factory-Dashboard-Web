import type { ReactNode } from 'react';
import { fmt } from '../calc';
import { EDITABLE_PROJECT_FIELDS, countEdits, type Edits, type RateKey } from '../edits';
import type { DashboardData } from '../types';
import { Card, DiscChip, Money } from '../ui';

type Props = { base: DashboardData; d: DashboardData; edits: Edits; setEdits: (e: Edits) => void };

const STATUS = [['A', 'A – Approved'], ['B', 'B – Approved with comments'], ['C', 'C – Revise and resubmit'], ['P', 'P – Pending']];
const RATES: [RateKey, string][] = [
  ['contingency', 'Contingency / unforeseen'], ['siteEstablishment', 'Site establishment'], ['siteOverhead', 'Site overhead / PM'],
  ['officeOverhead', 'Office overhead'], ['profit', 'Profit (on direct + overhead)'],
];

/** Set or clear one edited value; a value equal to the source value clears the edit. */
function patch<T extends object>(obj: T | undefined, key: string, value: unknown, original: unknown): T | undefined {
  const o = { ...(obj ?? {}) } as Record<string, unknown>;
  if (value === undefined || value === '' || value === original) delete o[key]; else o[key] = value;
  return Object.keys(o).length ? (o as T) : undefined;
}

function Field({ edited, children, onReset }: { edited: boolean; children: ReactNode; onReset: () => void }) {
  return (
    <span className={`edit-field ${edited ? 'edited' : ''}`}>
      {children}
      {edited && <button className="revert" title="Undo this edit" onClick={onReset}>↺</button>}
    </span>
  );
}

function Num({ value, original, onSet, step = 'any', width = 130, scale = 1 }: { value: number | null | undefined; original: number | null | undefined; onSet: (v: number | undefined) => void; step?: string; width?: number; scale?: number }) {
  const show = (v: number | null | undefined) => (v == null ? '' : String(Math.round(v * scale * 10000) / 10000));
  const edited = value !== original;
  return (
    <Field edited={edited} onReset={() => onSet(undefined)}>
      <input
        key={show(value)}
        type="number" step={step} defaultValue={show(value)} style={{ width }}
        onBlur={(e) => { const t = e.target.value.trim(); const v = t === '' ? undefined : Number(t) / scale; if (v === undefined || Number.isFinite(v)) onSet(v === undefined ? undefined : v); }}
        onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); }}
      />
    </Field>
  );
}

function Txt({ value, original, onSet, type = 'text', width = 260 }: { value: string; original: string; onSet: (v: string | undefined) => void; type?: string; width?: number }) {
  return (
    <Field edited={value !== original} onReset={() => onSet(undefined)}>
      <input key={value} type={type} defaultValue={value} style={{ width }}
        onBlur={(e) => onSet(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); }} />
    </Field>
  );
}

export default function Edit({ base, d, edits, setEdits }: Props) {
  const n = countEdits(edits);
  const set = (k: keyof Edits, v: unknown) => setEdits({ ...edits, [k]: v });
  const sub = <K extends 'bills' | 'plan' | 've'>(k: K, id: string, field: string, value: unknown, original: unknown) => {
    const all = { ...(edits[k] ?? {}) } as Record<string, object>;
    const p = patch(all[id], field, value, original);
    if (p) all[id] = p; else delete all[id];
    set(k, Object.keys(all).length ? all : undefined);
  };
  const r0 = base.costBreakdown.rates.Prem ?? Object.values(base.costBreakdown.rates)[0];
  const r = d.costBreakdown.rates.Prem ?? Object.values(d.costBreakdown.rates)[0];
  const months0 = Number(/([\d.]+)/.exec(base.programme.estimatedText)?.[1] ?? NaN);
  const months = edits.programme?.estimatedMonths ?? months0;

  return (
    <>
      <div className={`callout ${n ? 'warning' : ''}`} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
        <span>
          {n ? <><b>{n} edited value{n === 1 ? '' : 's'}.</b> Every tab, chart and the Excel/PDF reports use your edited figures. </> : <>Change any value below; every tab, chart and report updates straight away. </>}
          Edits are saved in this browser only. Edited fields are highlighted; ↺ undoes one.
        </span>
        {n > 0 && <button className="btn" onClick={() => setEdits({})}>Reset all edits</button>}
      </div>

      <div className="grid g2" style={{ marginTop: 12 }}>
        <Card title="Project details">
          <table className="summary-table edit-table"><tbody>
            {EDITABLE_PROJECT_FIELDS.map(([k, label]) => (
              <tr key={k}><td>{label}</td><td>
                <Txt value={d.project[k] ?? ''} original={base.project[k] ?? ''} onSet={(v) => set('project', patch(edits.project, k, v, base.project[k] ?? ''))} />
              </td></tr>
            ))}
          </tbody></table>
        </Card>
        <div>
          <Card title="Programme">
            <table className="summary-table edit-table"><tbody>
              <tr><td>Specified duration (days)</td><td><Num step="1" value={d.programme.specifiedDays} original={base.programme.specifiedDays} onSet={(v) => set('programme', patch(edits.programme, 'specifiedDays', v, base.programme.specifiedDays))} /></td></tr>
              <tr><td>Estimated duration (months)</td><td><Num value={months} original={months0} onSet={(v) => set('programme', patch(edits.programme, 'estimatedMonths', v, months0))} /></td></tr>
              <tr><td>Start date</td><td><Txt type="date" width={160} value={d.programme.anticipatedStart} original={base.programme.anticipatedStart} onSet={(v) => set('programme', patch(edits.programme, 'anticipatedStart', v, base.programme.anticipatedStart))} /></td></tr>
            </tbody></table>
          </Card>
          <Card title="Overhead and profit rates" subtitle="Percent. Applied to every bill: overhead on direct cost, profit on direct + overhead.">
            <table className="summary-table edit-table"><tbody>
              {RATES.map(([k, label]) => (
                <tr key={k}><td>{label}</td><td>
                  <Num value={r[k]} original={r0[k]} scale={100} width={90} onSet={(v) => set('rates', patch(edits.rates, k, v, r0[k]))} /> %
                </td></tr>
              ))}
              <tr><td><b>Total overhead</b></td><td><b>{((r.indirectTotal ?? 0) * 100).toFixed(2)}%</b></td></tr>
            </tbody></table>
          </Card>
        </div>
      </div>

      <Card title="Bills: direct cost and man-hours" subtitle="Overhead, profit and selling price are recalculated from the direct cost and the rates above (SAR)">
        <table className="edit-table">
          <thead><tr><th>Bill</th><th>Discipline</th><th>Direct cost</th><th>Man-hours</th><th style={{ textAlign: 'right' }}>Overhead</th><th style={{ textAlign: 'right' }}>Profit</th><th style={{ textAlign: 'right' }}>Selling</th></tr></thead>
          <tbody>
            {d.costBreakdown.bills.map((b) => {
              const o = base.costBreakdown.bills.find((x) => x.key === b.key)!;
              return (
                <tr key={b.key}>
                  <td>{b.label}</td><td><DiscChip name={b.discipline} /></td>
                  <td><Num value={b.direct} original={o.direct} width={140} onSet={(v) => sub('bills', b.key, 'direct', v, o.direct)} /></td>
                  <td><Num step="1" value={b.manhours} original={o.manhours} width={110} onSet={(v) => sub('bills', b.key, 'manhours', v, o.manhours)} /></td>
                  <td align="right"><Money v={b.indirect} /></td><td align="right"><Money v={b.profit} /></td><td align="right"><b><Money v={b.selling} /></b></td>
                </tr>
              );
            })}
          </tbody>
          <tfoot><tr><td colSpan={6}>Total selling price</td><td align="right">SAR {fmt(d.costBreakdown.bills.reduce((s, b) => s + (b.selling ?? 0), 0))}</td></tr></tfoot>
        </table>
      </Card>

      <Card title="Long lead items: approval status and lead times" subtitle="Lead time in weeks">
        <table className="edit-table">
          <thead><tr><th>Ref</th><th>Material</th><th>Discipline</th><th>Approval status</th><th>Min weeks</th><th>Max weeks</th></tr></thead>
          <tbody>
            {d.submissionPlans.items.map((p) => {
              const o = base.submissionPlans.items.find((x) => x.ref === p.ref)!;
              return (
                <tr key={p.ref}>
                  <td>{p.ref}</td><td>{p.material}</td><td><DiscChip name={p.discipline} /></td>
                  <td>
                    <Field edited={p.approvalStatus !== o.approvalStatus} onReset={() => sub('plan', p.ref, 'approvalStatus', undefined, o.approvalStatus)}>
                      <select value={p.approvalStatus ?? ''} onChange={(e) => sub('plan', p.ref, 'approvalStatus', e.target.value, o.approvalStatus)}>
                        {!p.approvalStatus && <option value="">–</option>}
                        {STATUS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                      </select>
                    </Field>
                  </td>
                  <td><Num step="1" width={80} value={p.leadMinWeeks} original={o.leadMinWeeks} onSet={(v) => sub('plan', p.ref, 'leadMinWeeks', v, o.leadMinWeeks)} /></td>
                  <td><Num step="1" width={80} value={p.leadMaxWeeks} original={o.leadMaxWeeks} onSet={(v) => sub('plan', p.ref, 'leadMaxWeeks', v, o.leadMaxWeeks)} /></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>

      <Card title="Value engineering: estimated savings" subtitle="SAR">
        <table className="edit-table">
          <thead><tr><th>ID</th><th>Proposal</th><th>Discipline</th><th>Estimated saving</th></tr></thead>
          <tbody>
            {d.valueEngineering.map((v) => {
              const o = base.valueEngineering.find((x) => x.id === v.id)!;
              return (
                <tr key={v.id}>
                  <td>{v.id}</td><td>{v.title}</td><td><DiscChip name={v.discipline} /></td>
                  <td><Num width={140} value={v.estimatedSaving} original={o.estimatedSaving} onSet={(x) => sub('ve', v.id, 'estimatedSaving', x, o.estimatedSaving)} /></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>
    </>
  );
}
