import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis, ReferenceLine } from 'recharts';
import { byDiscipline, costRows, fmtDate, hasFlag, COST_SHADES, DISCIPLINE_COLORS, discColor, tint, fmt, isFiltered, programme, sumBy, tadLines, tadTotals } from '../calc';
import type { DashboardData, Filters } from '../types';
import { EC } from '../editing';
import { Card, ChartTooltip, DataTable, DiscChip, DiscLegend, DiscTick, Kpi, Money, sarAxis, Unavailable } from '../ui';

const pct = (v: number | null | undefined) => (v == null ? '–' : `${(v * 100).toFixed(1)}%`);

export default function Overview({ d, f }: { d: DashboardData; f: Filters }) {
  const rows = costRows(d, f);
  const disc = byDiscipline(rows);
  const tot = {
    direct: sumBy(rows, (r) => r.direct),
    indirect: sumBy(rows, (r) => r.indirect),
    profit: sumBy(rows, (r) => r.profit),
    selling: sumBy(rows, (r) => r.selling),
    contingency: sumBy(rows, (r) => r.contingency),
    siteEst: sumBy(rows, (r) => r.siteEstablishment),
    siteOh: sumBy(rows, (r) => r.siteOverhead),
    officeOh: sumBy(rows, (r) => r.officeOverhead),
  };
  const mh = rows.map((r) => r.manhours);
  const mhKnown = sumBy(mh, (x) => x);
  const mhMissing = rows.filter((r) => r.manhours == null);
  const rates = d.costBreakdown.rates['Prem'];
  const prog = programme(d);
  const tad = tadTotals(tadLines(d, f));
  const s = d.costBreakdown.summary;
  const filtered = isFiltered(f);

  const tadByDisc = Object.keys(DISCIPLINE_COLORS)
    .map((k) => {
      const l = f.discipline === 'ALL' || f.discipline === k ? tadLines(d, { ...f, discipline: k }) : [];
      const t = tadTotals(l);
      return { discipline: k, Additions: t.additions, Omissions: t.omissions, Net: t.net, n: t.count };
    })
    .filter((x) => x.n > 0);

  return (
    <>
      {filtered && (
        <div className="callout">
          Building / floor filter active: costs are summed from the priced BOQ items that match the filter. Indirect cost and profit
          apply the CostBreakdown rates ({pct(rates.indirectTotal)} and {pct(rates.profit)}). Civil and architectural items are allocated to a
          building only where the BOQ description names it.
        </div>
      )}
      <div className="grid g2" style={{ marginTop: filtered ? 12 : 0 }}>
        <Card title="Project details" subtitle={d.site.source}>
          <table className="summary-table">
            <tbody>
              <tr><td>Project</td><td><EC coll="project" id="" field="name" value={d.project.name} width={260} /></td></tr>
              <tr><td>Client</td><td><EC coll="project" id="" field="client" value={d.project.client} width={260} /></td></tr>
              <tr><td>Location</td><td><EC coll="project" id="" field="location" value={d.project.location} width={260} /></td></tr>
              <tr><td>Main contractor</td><td><EC coll="project" id="" field="mainContractor" value={d.project.mainContractor} width={260} /></td></tr>
              <tr><td>Contract type</td><td><EC coll="project" id="" field="contractType" value={d.project.contractType} width={260} /></td></tr>
              <tr><td>Buildings</td><td>{d.site.buildingsOnPlan.length} ({d.site.buildingsOnPlan.map((b) => b.code).join(', ')}) + site works</td></tr>
              <tr><td>Floors</td><td>{d.site.floorsByBuilding
                ? Object.entries(d.site.floorsByBuilding).map(([b, fl]) => `${b}: ${fl.length}`).join(' · ')
                : <>{fmt(s.numberOfFloors)} (CostBreakdown, project level). Admin area: 2 floors (site plan). <Unavailable note="Floors for other buildings are not stated" /></>}</td></tr>
              <tr><td>Offices</td><td>{d.site.offices != null ? fmt(d.site.offices) : <Unavailable note="Office count not given in BOQ, cost breakdown or site plan" />}</td></tr>
              <tr><td>Total lot area</td><td>{fmt(d.site.totalLotArea, 2)} m²</td></tr>
              <tr><td>Built-up area (site plan)</td><td>{fmt(d.site.builtUpArea, 2)} m² (63.63% of lot)</td></tr>
              <tr><td>Built-up area (cost basis)</td><td>{fmt(s.builtUpArea)} m²{hasFlag(d, 'Built-up area') ? ' – basis differs from site plan, for review' : ' (gross floor area, all floors)'}</td></tr>
              <tr><td>Selling rate</td><td>SAR {fmt(d.costBreakdown.summary.grandTotal.rateSellingPerM2)} per m² (cost basis area)</td></tr>
            </tbody>
          </table>
        </Card>
        <Card title="Areas (site plan)" subtitle="Land utility schedule and functional areas, m²">
          <DataTable
            search={false}
            rows={[...d.site.landUse.map((x) => ({ group: 'Land use', name: x.name, area: x.area, pct: `${x.pct}% of lot`, h: '' })),
              ...d.site.functionalAreas.map((x) => ({ group: 'Built area', name: x.name, area: x.area, pct: `${x.pctOfBuilt}% of built`, h: x.height ?? '' }))]}
            columns={[
              { key: 'group', label: 'Type', value: (r) => r.group },
              { key: 'name', label: 'Area', value: (r) => r.name },
              { key: 'area', label: 'm²', value: (r) => r.area, render: (r) => fmt(r.area, 2), align: 'right' },
              { key: 'pct', label: 'Share', value: (r) => r.pct, align: 'right' },
              { key: 'h', label: 'Height', value: (r) => r.h },
            ]}
          />
          <h4 style={{ margin: '12px 0 6px', fontSize: 13 }}>Buildings on site plan</h4>
          <div className="pill-row">{d.site.buildingsOnPlan.map((b) => <span key={b.code} className="pill">{b.code} · {b.name}</span>)}</div>
        </Card>
      </div>

      <div className="kpis" style={{ marginTop: 4 }}>
        <Kpi label="Total selling price" value={`SAR ${fmt(tot.selling)}`} sub={`Markup on direct ${pct(tot.direct ? tot.selling / tot.direct - 1 : null)}`} />
        <Kpi label="Total direct cost" value={`SAR ${fmt(tot.direct)}`} sub={`${rows.length} bills`} />
        <Kpi label="Overhead (indirect)" value={`SAR ${fmt(tot.indirect)}`} sub={`${pct(rates.indirectTotal)} of direct cost`} />
        <Kpi label="Profit" value={`SAR ${fmt(tot.profit)}`} sub={`${pct(rates.profit)} of direct + indirect`} />
        <Kpi
          label="Estimated man-hours"
          value={fmt(mhKnown)}
          unavailable={mhKnown === 0}
          tone={mhMissing.length ? 'warning' : 'neutral'}
          sub={mhMissing.length ? `Excludes ${mhMissing.length} bill(s) with no man-hour data (mainly mechanical)` : `Avg labour rate SAR ${s.averageLabourRate}/hr`}
        />
        <Kpi
          label="Duration: specified vs estimated"
          value={prog.estDays != null ? `${prog.estDays} / ${prog.specDays} days` : '–'}
          tone={prog.variance != null && prog.variance > 0 ? 'critical' : 'good'}
          sub={prog.variance != null ? `${prog.variance > 0 ? 'Over by' : 'Within by'} ${Math.abs(prog.variance)} days` : 'Data unavailable'}
        />
        <Kpi label="Net tender adjustment" value={<Money v={tad.net} signed />} tone={tad.net < 0 ? 'warning' : 'critical'} sub={`${tad.count} adjusted lines`} />
        <Kpi label="Built-up area (cost basis)" value={`${fmt(s.builtUpArea)} m²`} tone={hasFlag(d, 'Built-up area') ? 'warning' : 'neutral'} sub={`Site plan footprint: ${fmt(d.site.builtUpArea, 2)} m²`} />
      </div>

      <div className="share-bar" title="Share of selling price by discipline">
        {disc.filter((x) => x.selling > 0).map((x) => (
          <div key={x.discipline} style={{ width: `${(x.selling / (tot.selling || 1)) * 100}%`, background: discColor(x.discipline) }} title={`${x.discipline}: ${pct(x.selling / (tot.selling || 1))}`} />
        ))}
      </div>
      <div className="kpis disc-kpis">
        {disc.map((x) => (
          <Kpi key={x.discipline} color={discColor(x.discipline)} label={x.discipline} value={`SAR ${fmt(x.selling)}`}
            sub={`${pct(tot.selling ? x.selling / tot.selling : null)} of selling · direct SAR ${fmt(x.direct)}`} />
        ))}
      </div>

      <div className="grid g2">
        <Card title="Cost breakdown by discipline" subtitle="Direct cost, overhead and profit stacked to the selling price (SAR)">
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={disc} layout="vertical" margin={{ left: 20, right: 20 }} barCategoryGap={10}>
              <CartesianGrid horizontal={false} stroke="#e7e7e7" />
              <XAxis type="number" tickFormatter={sarAxis} stroke="#666" fontSize={12} />
              <YAxis type="category" dataKey="discipline" width={170} stroke="#666" fontSize={12} tick={DiscTick} />
              <Tooltip content={<ChartTooltip />} cursor={{ fill: '#f3f4f6' }} />
              {(['direct', 'indirect', 'profit'] as const).map((k) => (
                <Bar key={k} dataKey={k} name={k === 'direct' ? 'Direct cost' : k === 'indirect' ? 'Overhead' : 'Profit'} stackId="a" stroke="#fff" strokeWidth={2}
                  radius={k === 'profit' ? [0, 4, 4, 0] : undefined}>
                  {disc.map((x) => <Cell key={x.discipline} fill={tint(discColor(x.discipline), COST_SHADES[k])} />)}
                </Bar>
              ))}
            </BarChart>
          </ResponsiveContainer>
          <DiscLegend names={disc.map((x) => x.discipline)} />
          <div className="legend">
            <span><i className="swatch" style={{ background: '#555' }} />Darkest = direct cost</span>
            <span><i className="swatch" style={{ background: tint('#555555', COST_SHADES.indirect) }} />Medium = overhead</span>
            <span><i className="swatch" style={{ background: tint('#555555', COST_SHADES.profit) }} />Lightest = profit</span>
          </div>
        </Card>

        <Card title="Direct vs selling cost per discipline" subtitle="Summary table (SAR)">
          <table>
            <thead>
              <tr>
                <th>Discipline</th><th style={{ textAlign: 'right' }}>Direct</th><th style={{ textAlign: 'right' }}>Overhead</th>
                <th style={{ textAlign: 'right' }}>Profit</th><th style={{ textAlign: 'right' }}>Selling</th><th style={{ textAlign: 'right' }}>Share</th>
                <th style={{ textAlign: 'right' }}>Man-hours</th>
              </tr>
            </thead>
            <tbody>
              {disc.map((x) => (
                <tr key={x.discipline}>
                  <td><DiscChip name={x.discipline} /></td>
                  <td align="right"><Money v={x.direct} /></td>
                  <td align="right"><Money v={x.indirect} /></td>
                  <td align="right"><Money v={x.profit} /></td>
                  <td align="right"><b><Money v={x.selling} /></b></td>
                  <td align="right">{pct(tot.selling ? x.selling / tot.selling : null)}</td>
                  <td align="right">{x.manhours == null ? <Unavailable /> : <>{fmt(x.manhours)}{!x.manhoursComplete && ' *'}</>}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td>Total</td>
                <td align="right"><Money v={tot.direct} /></td>
                <td align="right"><Money v={tot.indirect} /></td>
                <td align="right"><Money v={tot.profit} /></td>
                <td align="right"><Money v={tot.selling} /></td>
                <td align="right">100%</td>
                <td align="right">{fmt(mhKnown)}</td>
              </tr>
            </tfoot>
          </table>
          <p className="muted">* partial: some bills in this discipline have no man-hour figure in the source.</p>
        </Card>
      </div>

      <div className="grid g3">
        <Card title="Overhead & profit" subtitle="Rates from the CostBreakdown sheet (same for all disciplines)">
          <table className="summary-table">
            <tbody>
              <tr><td>Contingency / unforeseen</td><td align="right">{pct(rates.contingency)}</td><td align="right"><Money v={tot.contingency} /></td></tr>
              <tr><td>Site establishment</td><td align="right">{pct(rates.siteEstablishment)}</td><td align="right"><Money v={tot.siteEst} /></td></tr>
              <tr><td>Site overhead / PM</td><td align="right">{pct(rates.siteOverhead)}</td><td align="right"><Money v={tot.siteOh} /></td></tr>
              <tr><td>Office overhead</td><td align="right">{pct(rates.officeOverhead)}</td><td align="right"><Money v={tot.officeOh} /></td></tr>
              <tr><td><b>Total overhead</b></td><td align="right"><b>{pct(rates.indirectTotal)}</b></td><td align="right"><b><Money v={tot.indirect} /></b></td></tr>
              <tr><td><b>Profit</b> (on direct + overhead)</td><td align="right"><b>{pct(rates.profit)}</b></td><td align="right"><b><Money v={tot.profit} /></b></td></tr>
              <tr><td>Overall markup on direct</td><td align="right">{pct(tot.direct ? tot.selling / tot.direct - 1 : null)}</td><td /></tr>
            </tbody>
          </table>
        </Card>

        <Card title="Programme duration" subtitle="Specified (brief) vs estimate basis (CostBreakdown)">
          <div className="duration">
            <div className="dur-row"><span>Specified duration</span><div className="dur-bar"><div className="dur-fill" style={{ width: '100%', background: '#6b7280' }} /></div><b>{prog.specDays} days</b></div>
            <div className="dur-row">
              <span>Estimated ({d.programme.estimatedText.toLowerCase()})</span>
              <div className="dur-bar"><div className="dur-fill" style={{ width: `${Math.min(100, ((prog.estDays ?? 0) / prog.specDays) * 100)}%`, background: (prog.variance ?? 0) > 0 ? '#dc3c3d' : '#257de0' }} /></div>
              <b>{prog.estDays ?? '–'} days</b>
            </div>
          </div>
          {prog.variance != null && (
            <div className={`callout ${prog.variance > 0 ? 'critical' : 'good'}`}>
              Variance: <b>{prog.variance > 0 ? '+' : ''}{prog.variance} days</b> ({prog.variance > 0 ? 'delay against' : 'inside'} the specified duration).
              Estimated days = {prog.months} months × 365/12.{' '}
              {prog.start ? (
                <>Start <b>{fmtDate(prog.start)}</b>; specified completion <b>{fmtDate(prog.specFinish)}</b>; estimated completion <b>{fmtDate(prog.estFinish)}</b>.</>
              ) : (
                <>Start date: <b>{d.programme.anticipatedStart}</b>, so completion dates cannot be calculated.</>
              )}
            </div>
          )}
          <p className="muted">Sources: {d.programme.specifiedSource}; {d.programme.estimatedSource}.</p>
        </Card>

        <Card title="Tender adjustment summary" subtitle="Remeasured vs BOQ quantities, at selling rates">
          <table className="summary-table">
            <tbody>
              <tr><td>Additions</td><td align="right"><Money v={tad.additions} signed /></td></tr>
              <tr><td>Omissions</td><td align="right"><Money v={tad.omissions} signed /></td></tr>
              <tr><td><b>Net adjustment</b></td><td align="right"><b><Money v={tad.net} signed /></b></td></tr>
              {!filtered && f.discipline === 'ALL' && (
                <tr><td>TAD Summary sheet (check)</td><td align="right"><Money v={d.tadSummary.total} signed /></td></tr>
              )}
              <tr><td>Adjusted selling price</td><td align="right"><Money v={tot.selling + tad.net} /></td></tr>
            </tbody>
          </table>
          <ResponsiveContainer width="100%" height={170}>
            <BarChart data={tadByDisc} layout="vertical" stackOffset="sign" margin={{ left: 10, right: 16 }}>
              <CartesianGrid horizontal={false} stroke="#e7e7e7" />
              <XAxis type="number" tickFormatter={sarAxis} fontSize={11} stroke="#666" />
              <YAxis type="category" dataKey="discipline" width={150} fontSize={11} stroke="#666" tick={DiscTick} />
              <ReferenceLine x={0} stroke="#999" />
              <Tooltip content={<ChartTooltip />} />
              <Bar dataKey="Additions" stackId="t">{tadByDisc.map((x) => <Cell key={x.discipline} fill={discColor(x.discipline)} />)}</Bar>
              <Bar dataKey="Omissions" stackId="t">{tadByDisc.map((x) => <Cell key={x.discipline} fill={tint(discColor(x.discipline), 0.5)} />)}</Bar>
            </BarChart>
          </ResponsiveContainer>
          <div className="legend"><span>Right of zero (solid) = additions</span><span>Left of zero (light) = omissions</span></div>
        </Card>
      </div>

      <Card title="Cost by bill" subtitle={filtered ? 'Summed from BOQ items matching the filters' : 'From the CostBreakdown sheet'}>
        <DataTable
          rows={rows}
          pageSize={30}
          columns={[
            { key: 'label', label: 'Bill', value: (r) => r.label },
            { key: 'discipline', label: 'Discipline', value: (r) => r.discipline, render: (r) => <DiscChip name={r.discipline} /> },
            { key: 'direct', label: 'Direct (SAR)', value: (r) => r.direct, render: (r) => (filtered ? <Money v={r.direct} /> : <EC coll="bills" id={r.key} field="direct" kind="num" value={r.direct}><Money v={r.direct} /></EC>), align: 'right' },
            { key: 'indirect', label: 'Overhead', value: (r) => r.indirect, render: (r) => <Money v={r.indirect} />, align: 'right' },
            { key: 'profit', label: 'Profit', value: (r) => r.profit, render: (r) => <Money v={r.profit} />, align: 'right' },
            { key: 'selling', label: 'Selling (SAR)', value: (r) => r.selling, render: (r) => <b><Money v={r.selling} /></b>, align: 'right' },
            { key: 'mh', label: 'Man-hours', value: (r) => r.manhours, render: (r) => (filtered ? (r.manhours == null ? <Unavailable /> : fmt(r.manhours)) : <EC coll="bills" id={r.key} field="manhours" kind="num" value={r.manhours} width={90}>{r.manhours == null ? <Unavailable /> : fmt(r.manhours)}</EC>), align: 'right' },
            { key: 'tad', label: 'Tender adj.', value: (r) => d.tadSummary.byBill[r.key] ?? null, render: (r) => (r.key in d.tadSummary.byBill ? <Money v={d.tadSummary.byBill[r.key]} signed /> : <span className="muted">no TAD sheet</span>), align: 'right' },
          ]}
        />
      </Card>
    </>
  );
}

