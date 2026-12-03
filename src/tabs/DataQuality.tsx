import type { DashboardData } from '../types';
import { Badge, Card, DataTable, Kpi, Money } from '../ui';

export default function DataQuality({ d }: { d: DashboardData }) {
  const high = d.dataFlags.filter((f) => f.severity === 'high');
  return (
    <>
      <div className="kpis">
        <Kpi label="Items flagged for review" value={d.dataFlags.length} tone="warning" />
        <Kpi label="High priority" value={high.length} tone="critical" />
        <Kpi label="BOQ items parsed" value={d.items.length.toLocaleString()} sub="From 27 priced bill sheets" />
        <Kpi label="Data extracted" value={d.generatedAt.slice(0, 10)} sub="Run scripts/extract_data.py to refresh" />
      </div>
      <Card title="Data unavailable / for review" subtitle="Nothing below has been assumed – each needs a source or a decision">
        <DataTable
          rows={d.dataFlags}
          pageSize={40}
          empty="No open data gaps."
          columns={[
            { key: 'sev', label: 'Priority', value: (r) => r.severity, render: (r) => <Badge text={r.severity === 'high' ? 'High' : 'Medium'} /> },
            { key: 'area', label: 'Area', value: (r) => r.area },
            { key: 'item', label: 'Item', value: (r) => r.item },
            { key: 'detail', label: 'Detail', value: (r) => r.detail },
          ]}
        />
      </Card>
      <Card title="Reconciliation: BOQ items vs summary sheets" subtitle="Selling values in SAR. Differences show where totals in the workbook disagree.">
        <DataTable
          rows={d.reconciliation}
          pageSize={30}
          columns={[
            { key: 'label', label: 'Bill', value: (r) => r.label },
            { key: 'n', label: 'Items', value: (r) => r.itemsParsed, align: 'right' },
            { key: 'is', label: 'Sum of BOQ items', value: (r) => r.itemSelling, render: (r) => <Money v={r.itemSelling} />, align: 'right' },
            { key: 'cb', label: 'CostBreakdown', value: (r) => r.costBreakdownSelling, render: (r) => <Money v={r.costBreakdownSelling} />, align: 'right' },
            { key: 'bs', label: 'BILL SUMMARY', value: (r) => r.billSummarySelling, render: (r) => <Money v={r.billSummarySelling} />, align: 'right' },
            { key: 'diff', label: 'Items − CostBreakdown', value: (r) => (r.itemSelling ?? 0) - (r.costBreakdownSelling ?? 0), render: (r) => <Money v={(r.itemSelling ?? 0) - (r.costBreakdownSelling ?? 0)} signed />, align: 'right' },
            { key: 'ti', label: 'TAD (items)', value: (r) => r.tadItemSelling, render: (r) => (r.tadItemSelling == null ? '–' : <Money v={r.tadItemSelling} signed />), align: 'right' },
            { key: 'ts', label: 'TAD Summary', value: (r) => r.tadSummarySelling, render: (r) => (r.tadSummarySelling == null ? '–' : <Money v={r.tadSummarySelling} signed />), align: 'right' },
          ]}
        />
      </Card>
      <Card title="Source documents">
        <ul className="list">{d.sources.map((s) => <li key={s.file}><b>{s.file}</b> – {s.used}</li>)}</ul>
        <p className="muted">The electrical submission plan (PDF) and the site plan schedules (drawing) are transcribed in <code>scripts/manual_inputs.py</code>; all other values are read from the workbooks by <code>scripts/extract_data.py</code>.</p>
      </Card>
    </>
  );
}
