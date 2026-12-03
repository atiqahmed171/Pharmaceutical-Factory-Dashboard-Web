import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { DashboardData, Filters } from '../types';
import { EC } from '../editing';
import { Badge, Card, ChartTooltip, DataTable, DiscChip, DiscTick, Kpi, Unavailable } from '../ui';

const ORDER = ['Compliant', 'Partial - alternative proposed', 'Deviation', 'No specified list'];
const COLORS: Record<string, string> = { Compliant: '#0aac23', 'Partial - alternative proposed': '#fbb315', Deviation: '#dc3c3d', 'No specified list': '#9aa0a6' };

export default function Brands({ d, f }: { d: DashboardData; f: Filters }) {
  const rows = d.brandComparison.filter((b) => f.discipline === 'ALL' || b.discipline === f.discipline);
  const count = (s: string) => rows.filter((r) => r.status === s).length;
  const chart = [...new Set(rows.map((r) => r.discipline))].map((disc) => {
    const o: Record<string, string | number> = { discipline: disc };
    for (const s of ORDER) o[s] = rows.filter((r) => r.discipline === disc && r.status === s).length;
    return o;
  });
  const chinese = rows.filter((r) => r.manufacturerResults.some((m) => m.chineseOrigin));
  const hasCivil = d.brandComparison.some((b) => !['Electrical', 'Mechanical'].includes(b.discipline));
  const civilNote = !hasCivil && (f.discipline === 'ALL' || ['Civil & Structural', 'Architectural', 'Equipment & Conveying'].includes(f.discipline));

  return (
    <>
      <div className="kpis">
        <Kpi label="Submittal items compared" value={rows.length} sub="Electrical + mechanical submission plans" />
        <Kpi label="Compliant" value={count('Compliant')} tone="good" sub="All proposed brands on the preferred list" />
        <Kpi label="Alternative proposed" value={count('Partial - alternative proposed')} tone="warning" sub="Listed brand + a non-listed alternative" />
        <Kpi label="Deviations" value={count('Deviation')} tone="critical" sub="No proposed brand on the preferred list" />
        <Kpi label="No preferred-list entry" value={count('No specified list')} sub="Cannot be compared" />
        <Kpi label="Chinese-origin brands" value={chinese.length} tone={chinese.length ? 'critical' : 'good'} sub="Spec note: Chinese origin not accepted" />
      </div>
      {civilNote && (
        <div className="callout">
          Civil & architectural: the preferred manufacturers list has {d.specifiedBrands.filter((s) => s.category.startsWith('Civil')).length} civil/architectural items,
          but no civil/architectural submission plan was provided, so proposed brands for these trades are <Unavailable />.
        </div>
      )}
      <div className="grid g2" style={{ marginTop: 12 }}>
        <Card title="Compliance by discipline" subtitle="Number of submittal items">
          <ResponsiveContainer width="100%" height={Math.max(200, chart.length * 60 + 40)}>
            <BarChart data={chart} layout="vertical" margin={{ left: 10, right: 20 }}>
              <CartesianGrid horizontal={false} stroke="#e7e7e7" />
              <XAxis type="number" allowDecimals={false} fontSize={12} stroke="#666" />
              <YAxis type="category" dataKey="discipline" width={180} fontSize={12} stroke="#666" tick={DiscTick} />
              <Tooltip content={<ChartTooltip unit="items" />} />
              {ORDER.map((s) => <Bar key={s} dataKey={s} stackId="a" fill={COLORS[s]} stroke="#fff" strokeWidth={2} />)}
            </BarChart>
          </ResponsiveContainer>
          <div className="legend">{ORDER.map((s) => <span key={s}><i className="swatch" style={{ background: COLORS[s] }} />{s}</span>)}</div>
        </Card>
        <Card title="Specification notes" subtitle="Preferred manufacturers list">
          <ul className="list">{d.specNotes.map((n) => <li key={n}>{n}</li>)}</ul>
          <p className="muted">How status is decided: each proposed manufacturer is matched by name against the preferred-list entry for that material.
            Matching tolerates known spelling variants of manufacturer names.</p>
        </Card>
      </div>
      <Card title="Specified vs proposed manufacturers">
        <DataTable
          rows={rows}
          pageSize={20}
          columns={[
            { key: 'ref', label: 'Ref', value: (r) => r.ref },
            { key: 'disc', label: 'Discipline', value: (r) => r.discipline, render: (r) => <DiscChip name={r.discipline} /> },
            { key: 'material', label: 'Material', value: (r) => r.material, render: (r) => <><b>{r.material}</b><div className="muted">{r.system}</div></> },
            { key: 'specified', label: 'Specified (preferred list)', value: (r) => r.specified ?? '', render: (r) => r.specified ? <><div>{r.specified}</div><div className="muted">{r.specifiedItems.join('; ')}</div></> : <Unavailable /> },
            {
              key: 'proposed', label: 'Proposed (submission plan)', value: (r) => r.proposed,
              render: (r) => (
                <EC coll="brands" id={r.ref} field="proposed" kind="area" value={r.proposed}><div className="pill-row">
                  {r.manufacturerResults.map((m) => (
                    <span key={m.manufacturer} className={`badge ${m.status === 'Compliant' ? 'good' : m.status === 'Deviation' ? 'critical' : 'neutral'}`} title={m.status}>
                      {m.status === 'Compliant' ? '✓' : m.status === 'Deviation' ? '✕' : '?'} {m.manufacturer}{m.chineseOrigin ? ' (CN)' : ''}
                    </span>
                  ))}
                </div></EC>
              ),
            },
            { key: 'supplier', label: 'Supplier', value: (r) => r.supplier, render: (r) => <EC coll="brands" id={r.ref} field="supplier" value={r.supplier} width={150} /> },
            { key: 'status', label: 'Status', value: (r) => r.status, render: (r) => <EC coll="brands" id={r.ref} field="status" kind="select" options={ORDER.map((s) => [s, s])} value={r.status}><Badge text={r.status} /></EC> },
            { key: 'approval', label: 'Approval requirement', value: (r) => r.approval, render: (r) => <EC coll="brands" id={r.ref} field="approval" kind="area" value={r.approval} /> },
          ]}
        />
      </Card>
    </>
  );
}
