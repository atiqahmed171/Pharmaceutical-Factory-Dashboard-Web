import { DISCIPLINE_COLORS, DISCIPLINES, filteredItems, fmt, sumBy } from '../calc';
import type { DashboardData, Filters } from '../types';
import { Badge, Card, DataTable, Money } from '../ui';
import { EC } from '../editing';

const EXCLUDED = /exclud/i;

export default function Scope({ d, f }: { d: DashboardData; f: Filters }) {
  const items = filteredItems(d, f);
  const discs = DISCIPLINES.filter((x) => f.discipline === 'ALL' || x === f.discipline);
  const exclusions = d.priceTags.filter((t) => EXCLUDED.test(t.text));
  const assumptions = d.priceTags.filter((t) => !EXCLUDED.test(t.text));

  const sections = (disc: string) => {
    const m = new Map<string, { section: string; bill: string; value: number; n: number }>();
    for (const i of items.filter((x) => x.discipline === disc)) {
      const k = `${i.bill}|${i.section || i.group || '(no heading)'}`;
      const e = m.get(k) ?? { section: i.section || i.group || '(no heading)', bill: i.billLabel, value: 0, n: 0 };
      e.value += i.amount ?? 0;
      e.n += 1;
      m.set(k, e);
    }
    return [...m.values()].sort((a, b) => b.value - a.value);
  };

  return (
    <>
      <div className="grid g2">
        <Card title="Exclusions" subtitle="From 'Price tags & assumptions' in the bill workbook">
          <ul className="list">
            {exclusions.map((e) => (
              <li key={e.no}><Badge text="High" /> #{e.no}: <EC coll="notes" id={`PT-${e.no}`} field="text" kind="area" value={e.text} /></li>
            ))}
          </ul>
        </Card>
        <Card title="Key assumptions & qualifications" subtitle="Pricing basis stated by the estimator">
          <ul className="list">
            {assumptions.map((e) => (
              <li key={e.no}>#{e.no}: <EC coll="notes" id={`PT-${e.no}`} field="text" kind="area" value={e.text} /></li>
            ))}
          </ul>
        </Card>
      </div>

      <Card title="Key responsibilities (general conditions in the MEP bills)" subtitle="Apply to all electrical and mechanical bills">
        <ul className="list" style={{ columns: 2, columnGap: 32 }}>
          {d.generalNotes.map((n) => (
            <li key={n.no}><EC coll="notes" id={`GN-${n.no}`} field="text" kind="area" value={n.text} /></li>
          ))}
        </ul>
      </Card>

      {discs.map((disc) => {
        const secs = sections(disc);
        if (!secs.length) return null;
        const total = sumBy(secs, (s) => s.value);
        const bills = [...new Set(items.filter((i) => i.discipline === disc).map((i) => i.billLabel))];
        return (
          <Card
            key={disc}
            className="scope-disc"
            style={{ borderTopColor: DISCIPLINE_COLORS[disc] }}
            title={<><span className="swatch" style={{ background: DISCIPLINE_COLORS[disc], marginRight: 8 }} />{disc}</>}
            subtitle={`${bills.length} bill(s) · ${secs.length} work sections · ${fmt(items.filter((i) => i.discipline === disc).length)} priced items · SAR ${fmt(total)} (inclusions = priced sections)`}
          >
            <div className="pill-row" style={{ marginBottom: 10 }}>{bills.map((b) => <span key={b} className="pill">{b}</span>)}</div>
            <DataTable
              rows={secs}
              pageSize={10}
              columns={[
                { key: 'section', label: 'Included work section', value: (r) => r.section },
                { key: 'bill', label: 'Bill', value: (r) => r.bill },
                { key: 'n', label: 'Items', value: (r) => r.n, align: 'right' },
                { key: 'value', label: 'Selling (SAR)', value: (r) => r.value, render: (r) => <Money v={r.value} />, align: 'right' },
                { key: 'share', label: 'Share', value: (r) => r.value / total, render: (r) => `${((r.value / total) * 100).toFixed(1)}%`, align: 'right' },
              ]}
            />
          </Card>
        );
      })}
    </>
  );
}
