import { discColor, fmt, tadLines, tadTotals } from '../calc';
import type { DashboardData, Filters } from '../types';
import { Card, DiscChip, Kpi, Money, Unavailable } from '../ui';
import { EC } from '../editing';

export default function ValueEng({ d, f }: { d: DashboardData; f: Filters }) {
  const rows = d.valueEngineering.filter((v) => f.discipline === 'ALL' || v.discipline === f.discipline);
  const stake = rows.reduce((s, v) => s + (v.valueAtStake ?? 0), 0);
  const t = tadTotals(tadLines(d, f));
  const saving = rows.reduce((s, v) => s + (v.estimatedSaving ?? 0), 0);
  return (
    <>
      <div className="kpis">
        <Kpi label="VE opportunities" value={rows.length} sub="From estimator assumptions and submission plans" />
        <Kpi label="BOQ value affected" value={`SAR ${fmt(stake)}`} sub="Selling value of linked BOQ items (exposure, not saving)" />
        {saving > 0
          ? <Kpi label="Estimated VE savings" value={`SAR ${fmt(saving)}`} tone="good" sub={`${rows.filter((v) => v.estimatedSaving != null).length} of ${rows.length} items priced`} />
          : <Kpi label="Quantified VE savings" value="" unavailable sub="No alternative prices in the sources" />}
        <Kpi label="Measured quantity savings" value={<Money v={t.omissions} signed />} tone="good" sub="Omissions from remeasurement (Quantity tab)" />
      </div>
      {saving === 0 && <div className="callout">
        Savings are only shown when the source documents contain both the original and the proposed price. None of the VE items below has an
        alternative price in the sources, so each saving is marked for review. "BOQ value affected" is the current selling value of the BOQ items the
        proposal touches.
      </div>}
      {rows.map((v) => (
        <Card key={v.id} className="ve-card" style={{ borderLeftColor: discColor(v.discipline) }} title={`${v.id} · ${v.title}`} subtitle={<><DiscChip name={v.discipline} /> · Source: {v.source}</>}>
          <div className="ve-grid">
            <div><h4>Original (specified)</h4>{v.original}</div>
            <div><h4>Proposed</h4><EC coll="ve" id={v.id} field="proposed" kind="area" value={v.proposed} /></div>
            <div><h4>BOQ value affected</h4>{v.valueAtStake == null ? <Unavailable /> : <>SAR {fmt(v.valueAtStake)} <span className="muted">({v.linkedItems.length} BOQ item{v.linkedItems.length === 1 ? '' : 's'}; direct SAR {fmt(v.directAtStake)})</span></>}</div>
            <div><h4>Estimated saving</h4><EC coll="ve" id={v.id} field="estimatedSaving" kind="num" value={v.estimatedSaving}>{v.estimatedSaving == null ? <Unavailable note="No priced alternative in the sources" /> : <><Money v={v.estimatedSaving} />{v.savingBasis && <div className="muted">{v.savingBasis}</div>}</>}</EC></div>
            <div><h4>Technical implications</h4>{v.implications}</div>
            <div><h4>Recommendation</h4><EC coll="ve" id={v.id} field="recommendation" kind="area" value={v.recommendation} /></div>
          </div>
        </Card>
      ))}
    </>
  );
}
