import { riskRegister } from '../calc';
import type { DashboardData, Filters } from '../types';
import { EC } from '../editing';
import { Badge, Card, DataTable, DiscChip, Kpi, Money, Unavailable } from '../ui';

export default function Risks({ d, f }: { d: DashboardData; f: Filters }) {
  const all = riskRegister(d);
  const rows = all.filter((r) => f.discipline === 'ALL' || r.discipline === f.discipline || r.discipline === 'All');
  const n = (s: string) => rows.filter((r) => r.severity === s).length;
  const net = all.find((r) => r.id === 'C-01')?.costImpact ?? null;
  return (
    <>
      <div className="kpis">
        <Kpi label="Risk items" value={rows.length} sub="Derived from the source data" />
        <Kpi label="Critical" value={n('Critical')} tone="critical" />
        <Kpi label="High" value={n('High')} tone="warning" />
        <Kpi label="Medium" value={n('Medium')} />
        <Kpi label="Net tender adjustment" value={<Money v={net} signed />} sub="Largest quantified commercial risk" tone="critical" />
        <Kpi label="Unquantified items" value={rows.filter((r) => r.costImpact == null).length} tone={rows.some((r) => r.costImpact == null) ? 'warning' : 'good'} sub={rows.some((r) => r.costImpact == null) ? 'Cost impact not in sources – for review' : 'All risks have a cost figure'} />
      </div>
      {(['Commercial', 'Technical', 'Contractual'] as const).map((cat) => (
        <Card key={cat} title={`${cat} risks`}>
          <DataTable
            search={false}
            rows={rows.filter((r) => r.category === cat)}
            pageSize={20}
            columns={[
              { key: 'id', label: 'ID', value: (r) => r.id, width: '70px' },
              { key: 'sev', label: 'Severity', value: (r) => ['Critical', 'High', 'Medium'].indexOf(r.severity), render: (r) => <EC coll="risks" id={r.id} field="severity" kind="select" options={[['Critical', 'Critical'], ['High', 'High'], ['Medium', 'Medium']]} value={r.severity}><Badge text={r.severity} /></EC> },
              { key: 'item', label: 'Item', value: (r) => r.item, render: (r) => <><b>{r.item}</b><div className="muted"><DiscChip name={r.discipline} /></div></> },
              { key: 'reason', label: 'Reason', value: (r) => r.reason, width: '34%' },
              {
                key: 'impact', label: 'Cost impact (SAR)', value: (r) => r.costImpact, align: 'right',
                render: (r) => <EC coll="risks" id={r.id} field="costImpact" kind="num" value={r.costImpact}>{r.costImpact == null ? <Unavailable note={r.impactBasis} /> : <><Money v={r.costImpact} signed={r.costImpact < 0} /><div className="muted">{r.impactBasis}</div></>}</EC>,
              },
              { key: 'action', label: 'Recommended action', value: (r) => r.action, width: '24%', render: (r) => <EC coll="risks" id={r.id} field="action" kind="area" value={r.action} /> },
              { key: 'src', label: 'Source', value: (r) => r.source, render: (r) => <span className="muted">{r.source}</span> },
            ]}
          />
        </Card>
      ))}
    </>
  );
}
