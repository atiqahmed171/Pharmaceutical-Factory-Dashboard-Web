import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { discColor, fmt, tadLines, tadTotals, tint, type TadLine } from '../calc';
import type { DashboardData, Filters } from '../types';
import { EC } from '../editing';
import { Card, ChartTooltip, DataTable, DiscLegend, Kpi, Money, sarAxis, type Column } from '../ui';

const short = (s: string, n = 90) => (s.length > n ? s.slice(0, n - 1) + '…' : s);

export default function Quantities({ d, f }: { d: DashboardData; f: Filters }) {
  const lines = tadLines(d, f);
  const noTad = d.costBreakdown.bills.filter((b) => !(b.key in d.tadSummary.byBill));
  const t = tadTotals(lines);
  const savings = lines.filter((l) => l.amount < 0).sort((a, b) => a.amount - b.amount);
  const adds = lines.filter((l) => l.amount > 0).sort((a, b) => b.amount - a.amount);
  const byBill = new Map<string, { bill: string; discipline: string; Additions: number; Omissions: number }>();
  for (const l of lines) {
    const e = byBill.get(l.billLabel) ?? { bill: l.billLabel, discipline: l.discipline, Additions: 0, Omissions: 0 };
    if (l.amount > 0) e.Additions += l.amount; else e.Omissions += l.amount;
    byBill.set(l.billLabel, e);
  }
  const chart = [...byBill.values()].sort((a, b) => a.Additions + a.Omissions - (b.Additions + b.Omissions));
  const boqBase = lines.filter((l) => l.matched && l.boqQty != null && l.rate != null).reduce((s, l) => s + (l.boqQty ?? 0) * (l.rate ?? 0), 0);
  // rate differences on electrical adjustment sheets (adjustment priced at a different selling rate than the bill)
  const rateDiff = d.items.filter((i) => i.tadRate != null && i.rate != null && Math.abs(i.tadRate - i.rate) > 0.05 && (f.discipline === 'ALL' || i.discipline === f.discipline));

  const cols: Column<TadLine>[] = [
    { key: 'bill', label: 'Bill', value: (r) => r.billLabel, render: (r) => <span className="disc-chip" title={r.discipline}><i className="swatch" style={{ background: discColor(r.discipline) }} />{r.billLabel}</span> },
    { key: 'code', label: 'Item', value: (r) => r.code },
    { key: 'desc', label: 'Description', value: (r) => r.description, render: (r) => <span title={r.description}>{short(r.description)}</span> },
    { key: 'unit', label: 'Unit', value: (r) => r.unit },
    { key: 'boq', label: 'BOQ qty', value: (r) => r.boqQty, render: (r) => (r.boqQty == null ? <span className="muted">not in bill</span> : <EC coll="items" id={r.id} field="qty" kind="num" width={90} value={r.boqQty}>{fmt(r.boqQty, 2)}</EC>), align: 'right' },
    { key: 'meas', label: 'Measured qty', value: (r) => r.measuredQty, render: (r) => (r.measuredQty == null ? '–' : fmt(r.measuredQty, 2)), align: 'right' },
    { key: 'var', label: 'Variance', value: (r) => r.adjQty, render: (r) => (r.matched ? <EC coll="items" id={r.id} field="tadQty" kind="num" width={90} value={r.adjQty}><Money v={r.adjQty} digits={2} signed /></EC> : <Money v={r.adjQty} digits={2} signed />), align: 'right' },
    { key: 'varp', label: 'Var %', value: (r) => (r.boqQty ? r.adjQty / r.boqQty : null), render: (r) => (r.boqQty ? `${((r.adjQty / r.boqQty) * 100).toFixed(0)}%` : '–'), align: 'right' },
    { key: 'rate', label: 'Rate', value: (r) => r.rate, render: (r) => (r.matched ? <EC coll="items" id={r.id} field="rate" kind="num" width={90} value={r.rate}>{fmt(r.rate, 2)}</EC> : fmt(r.rate, 2)), align: 'right' },
    { key: 'amt', label: 'Financial impact (SAR)', value: (r) => r.amount, render: (r) => <b><Money v={r.amount} signed /></b>, align: 'right' },
  ];

  return (
    <>
      <div className="kpis">
        <Kpi label="Adjusted BOQ lines" value={fmt(t.count)} sub={`${lines.filter((l) => !l.matched).length} lines not found in the priced bill`} />
        <Kpi label="Additional quantities" value={<Money v={t.additions} signed />} tone="critical" sub={`${adds.length} lines`} />
        <Kpi label="Omitted quantities (savings)" value={<Money v={t.omissions} signed />} tone="good" sub={`${savings.length} lines`} />
        <Kpi label="Net financial impact" value={<Money v={t.net} signed />} tone={t.net < 0 ? 'good' : 'critical'} sub={boqBase ? `${((t.net / boqBase) * 100).toFixed(1)}% of affected BOQ value` : undefined} />
        <Kpi label="Bills without a TAD sheet" value={noTad.length} sub={noTad.length ? 'No measured quantities – for review' : 'All bills remeasured'} tone={noTad.length ? 'warning' : 'good'} />
      </div>
      <div className="callout">
        Measured quantity = BOQ quantity + tender adjustment quantity (adjustment sheets in the bill workbook).
        {noTad.length > 0 && <> Bills without an adjustment sheet ({noTad.map((b) => b.label).join(', ')}) have no measured quantities in the sources.</>}
      </div>
      <Card title="Additions and omissions by bill" subtitle="SAR at selling rates" className="" >
        <ResponsiveContainer width="100%" height={Math.max(240, chart.length * 26 + 40)}>
          <BarChart data={chart} layout="vertical" stackOffset="sign" margin={{ left: 20, right: 30 }}>
            <CartesianGrid horizontal={false} stroke="#e7e7e7" />
            <XAxis type="number" tickFormatter={sarAxis} fontSize={12} stroke="#666" />
            <YAxis type="category" dataKey="bill" width={250} fontSize={11.5} stroke="#666" />
            <ReferenceLine x={0} stroke="#999" />
            <Tooltip content={<ChartTooltip />} cursor={{ fill: '#f3f4f6' }} />
            <Bar dataKey="Additions" stackId="a" radius={[0, 4, 4, 0]}>{chart.map((c) => <Cell key={c.bill} fill={discColor(c.discipline)} />)}</Bar>
            <Bar dataKey="Omissions" stackId="a" radius={[4, 0, 0, 4]}>{chart.map((c) => <Cell key={c.bill} fill={tint(discColor(c.discipline), 0.5)} />)}</Bar>
          </BarChart>
        </ResponsiveContainer>
        <DiscLegend names={[...new Set(chart.map((c) => c.discipline))]} />
        <div className="legend"><span>Right of zero (solid) = additions (cost increase)</span><span>Left of zero (light) = omissions (saving)</span></div>
      </Card>
      <div className="grid g2">
        <Card title="Top 10 cost savings (omitted quantities)">
          <DataTable search={false} rows={savings.slice(0, 10)} columns={[cols[0], cols[2], cols[6], cols[9]]} />
        </Card>
        <Card title="Top 10 cost increases (additional quantities)">
          <DataTable search={false} rows={adds.slice(0, 10)} columns={[cols[0], cols[2], cols[6], cols[9]]} />
        </Card>
      </div>
      {rateDiff.length > 0 && (
        <div className="callout">
          {rateDiff.length} adjusted items are priced in the adjustment sheet at a different selling rate than in the priced bill (mainly electrical).
          The financial impact uses the adjustment-sheet rate, as in the source.
        </div>
      )}
      <Card title="Quantity variance register" subtitle="All adjusted lines – sortable and searchable">
        <DataTable rows={lines} columns={cols} pageSize={30} />
      </Card>
    </>
  );
}
