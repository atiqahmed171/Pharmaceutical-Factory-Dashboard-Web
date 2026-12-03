import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { fmtDate, isApproved, leadClass, orderBy, programme } from '../calc';
import type { DashboardData, Filters } from '../types';
import { Badge, Card, DataTable, DiscChip, Kpi, Unavailable } from '../ui';
import { EC, useEditing } from '../editing';

const CLASS_COLOR: Record<string, string> = { Critical: '#dc3c3d', High: '#f18a59', Medium: '#fbb315', Low: '#0aac23', Unknown: '#9aa0a6' };

export default function LongLead({ d, f }: { d: DashboardData; f: Filters }) {
  const spec = d.programme.specifiedDays;
  const rows = d.submissionPlans.items
    .filter((p) => f.discipline === 'ALL' || p.discipline === f.discipline)
    .map((p) => ({ ...p, cls: leadClass(p), maxDays: p.leadMaxWeeks != null ? Math.round(p.leadMaxWeeks * 7) : null, orderBy: orderBy(d, p) }))
    .sort((a, b) => (b.leadMaxWeeks ?? 0) - (a.leadMaxWeeks ?? 0));
  const longRows = rows.filter((r) => r.longShort === 'LONG');
  const chart = rows.filter((r) => (r.leadMaxWeeks ?? 0) >= 8).map((r) => ({
    name: `${r.ref} ${r.material.length > 34 ? r.material.slice(0, 33) + '…' : r.material}`,
    min: r.leadMinWeeks ?? 0,
    range: (r.leadMaxWeeks ?? 0) - (r.leadMinWeeks ?? 0),
    cls: r.cls,
  }));
  const maxW = Math.max(0, ...rows.map((r) => r.leadMaxWeeks ?? 0));
  const n = (c: string) => rows.filter((r) => r.cls === c).length;
  const prog = programme(d);
  const approved = rows.filter((r) => isApproved(r.approvalStatus)).length;
  const withOrder = rows.filter((r) => r.orderBy).sort((a, b) => +a.orderBy! - +b.orderBy!);
  const firstOrder = withOrder[0];
  const overdue = withOrder.filter((r) => prog.start && +r.orderBy! - +prog.start <= 30 * 864e5);
  const { on: editOn } = useEditing();
  const brandStatus = new Map(d.brandComparison.map((b) => [b.ref, b.status]));

  return (
    <>
      <div className="kpis">
        <Kpi label="Materials listed" value={rows.length} sub={`${longRows.length} marked LONG lead in the plans`} />
        <Kpi label="Critical (≥ 12 weeks)" value={n('Critical')} tone="critical" />
        <Kpi label="High (8–12 weeks)" value={n('High')} tone="warning" />
        <Kpi label="Longest lead time" value={`${maxW} weeks`} sub={`${Math.round((maxW * 7 * 100) / spec)}% of the ${spec}-day programme`} tone="critical" />
        <Kpi label="Submittals approved" value={`${approved} / ${rows.length}`} tone={approved === rows.length ? 'good' : 'critical'} sub={approved ? 'Approved or approved with comments' : 'All pending; planned submission dates TBC'} />
        {firstOrder
          ? <Kpi label="Earliest order-by date" value={fmtDate(firstOrder.orderBy)} tone="critical" sub={`${firstOrder.ref} ${firstOrder.material}`} />
          : <Kpi label="Latest order dates" value="" unavailable sub="Needs start date (TBC) and approval durations" />}
      </div>
      {firstOrder ? (
        <div className="callout">
          Order-by date = start date ({fmtDate(prog.start)}) + day the item is needed on site − maximum lead time. {overdue.length} item(s) must be ordered
          within 30 days of the start date.
        </div>
      ) : (
        <div className="callout critical">
          Programme impact is shown as lead time against the {spec}-day programme. Order-by dates and float cannot be calculated because the start date,
          submittal approval periods and installation sequence are not in the source documents. Lead times exclude submittal approval time.
        </div>
      )}
      <Card title="Lead time range – items of 8 weeks or more" subtitle="Bars run from minimum to maximum quoted lead time (weeks). Colour = lead-time class.">
        <ResponsiveContainer width="100%" height={Math.max(220, chart.length * 26 + 40)}>
          <BarChart data={chart} layout="vertical" margin={{ left: 20, right: 30 }} barCategoryGap={6}>
            <CartesianGrid horizontal={false} stroke="#e7e7e7" />
            <XAxis type="number" domain={[0, 20]} fontSize={12} stroke="#666" label={{ value: 'weeks', position: 'insideBottomRight', offset: -4, fontSize: 11 }} />
            <YAxis type="category" dataKey="name" width={300} fontSize={11.5} stroke="#666" />
            <ReferenceLine x={12} stroke="#dc3c3d" strokeDasharray="4 3" label={{ value: '12 wk', fontSize: 11, fill: '#9b1c1c', position: 'top' }} />
            <Tooltip
              cursor={{ fill: '#f3f4f6' }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const p = payload[0].payload as { name: string; min: number; range: number; cls: string };
                return <div className="chart-tip"><div className="tip-title">{p.name}</div>{p.min}–{p.min + p.range} weeks · {p.cls}</div>;
              }}
            />
            <Bar dataKey="min" stackId="a" fill="transparent" />
            <Bar dataKey="range" stackId="a" radius={[4, 4, 4, 4]} shape={(props: unknown) => {
              const { x, y, width, height, payload } = props as { x: number; y: number; width: number; height: number; payload: { cls: string } };
              return <rect x={x} y={y} width={Math.max(width, 4)} height={height} rx={4} fill={CLASS_COLOR[payload.cls]} />;
            }} />
          </BarChart>
        </ResponsiveContainer>
        <div className="legend">{Object.entries(CLASS_COLOR).slice(0, 4).map(([k, v]) => <span key={k}><i className="swatch" style={{ background: v }} />{k}</span>)}</div>
      </Card>
      <Card title="Long lead register">
        <DataTable
          rows={rows}
          pageSize={25}
          columns={[
            { key: 'ref', label: 'Ref', value: (r) => r.ref },
            { key: 'disc', label: 'Discipline', value: (r) => r.discipline, render: (r) => <DiscChip name={r.discipline} sub={r.system} /> },
            { key: 'mat', label: 'Equipment / material', value: (r) => r.material },
            { key: 'mfr', label: 'Proposed manufacturer', value: (r) => r.manufacturerText },
            { key: 'ls', label: 'Plan class', value: (r) => r.longShort ?? '' },
            { key: 'lt', label: 'Lead time', value: (r) => r.leadMaxWeeks, render: (r) => (editOn ? <><EC coll="plan" id={r.ref} field="leadMinWeeks" kind="num" width={60} value={r.leadMinWeeks} /> – <EC coll="plan" id={r.ref} field="leadMaxWeeks" kind="num" width={60} value={r.leadMaxWeeks} /> wk</> : r.leadTimeText ?? <Unavailable />) },
            { key: 'days', label: 'Max days', value: (r) => r.maxDays, align: 'right' },
            { key: 'pct', label: '% of programme', value: (r) => r.maxDays, render: (r) => (r.maxDays == null ? '–' : `${Math.round((r.maxDays * 100) / spec)}%`), align: 'right' },
            { key: 'cls', label: 'Programme impact', value: (r) => ['Critical', 'High', 'Medium', 'Low', 'Unknown'].indexOf(r.cls), render: (r) => <Badge text={r.cls} /> },
            { key: 'brand', label: 'Brand status', value: (r) => brandStatus.get(r.ref) ?? '', render: (r) => <Badge text={brandStatus.get(r.ref) ?? 'Unknown'} /> },
            ...(firstOrder ? [{ key: 'ob', label: 'Order by', value: (r: (typeof rows)[number]) => (r.orderBy ? +r.orderBy : null), render: (r: (typeof rows)[number]) => fmtDate(r.orderBy) }] : []),
            { key: 'sub', label: 'Submission', value: (r) => r.submissionPlanned ?? '', render: (r) => <span className="muted">{r.submissionPlanned ?? '–'} / status <EC coll="plan" id={r.ref} field="approvalStatus" kind="select" options={[['A', 'A – Approved'], ['B', 'B – Approved w/ comments'], ['C', 'C – Revise'], ['P', 'P – Pending']]} value={r.approvalStatus}>{r.approvalStatus ?? '–'}</EC></span> },
          ]}
        />
        <p className="muted">Programme impact class: Critical ≥ 12 weeks, High 8–12, Medium 4–8, Low &lt; 4 (max quoted lead time). Items that are also brand deviations need approval before ordering, which extends the effective lead time.</p>
      </Card>
    </>
  );
}
