import React from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppCtx, FilterBar, useDashboard } from "../App";
import { Rollup } from "../api";
import { Card, DISC_COLOR, ErrorBox, fmt, money, OTHER, pct, SERIES, Spinner } from "../ui";

export default function Disciplines() {
  const { project, filters } = React.useContext(AppCtx);
  const { data, error, loading } = useDashboard();
  const [open, setOpen] = React.useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Spinner />;
  const rows = data.by_discipline;
  const k = data.kpis;
  const hl = (c: string) => (filters.cost_category === c ? "hl" : "");
  return (
    <div className={loading ? "loading-fade" : ""}>
      <div className="page-head"><h1>Discipline-wise cost breakdown</h1></div>
      <FilterBar options={data.options} show={["plot", "building", "division", "doc_type", "cost_category"]} />
      <div className="disc-grid">
        {rows.map((d) => (
          <DisciplineCard key={d.discipline} d={d} cur={project.currency} open={open === d.discipline} onToggle={() => setOpen(open === d.discipline ? null : d.discipline)} hl={filters.cost_category} />
        ))}
      </div>
      <Card title="Direct cost split by category">
        <ResponsiveContainer width="100%" height={340}>
          <BarChart data={rows.filter((r) => r.direct_cost)} margin={{ left: 8, right: 8 }} barCategoryGap={10}>
            <CartesianGrid vertical={false} stroke="#e5e9f0" />
            <XAxis dataKey="discipline" tick={{ fontSize: 10 }} interval={0} angle={-15} textAnchor="end" height={60} />
            <YAxis tickFormatter={(v) => money(v)} tick={{ fontSize: 11 }} />
            <Tooltip formatter={(v: any) => fmt(Number(v))} />
            <Legend />
            <Bar isAnimationActive={false} dataKey="material" name="Material" stackId="a" fill={SERIES[0]} stroke="#fff" />
            <Bar isAnimationActive={false} dataKey="labour" name="Labour" stackId="a" fill={SERIES[1]} stroke="#fff" />
            <Bar isAnimationActive={false} dataKey="equipment" name="Equipment" stackId="a" fill={SERIES[2]} stroke="#fff" />
            <Bar isAnimationActive={false} dataKey="subcontract" name="Subcontract" stackId="a" fill={SERIES[3]} stroke="#fff" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
        {rows.some((r) => r.direct_cost && r.material === null && r.labour === null && r.subcontract === null) && (
          <p className="note warn">
            No material / labour / equipment / subcontract split in the approved documents for:{" "}
            {rows.filter((r) => r.direct_cost && r.material === null && r.labour === null && r.subcontract === null).map((r) => r.discipline).join(", ")} – flagged for review.
          </p>
        )}
      </Card>
      <Card title="Discipline summary table">
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Discipline</th><th className="num">BOQ lines</th><th className="num">Total BOQ qty</th>
                <th className={`num ${hl("material")}`}>Material</th><th className={`num ${hl("labour")}`}>Labour</th>
                <th className={`num ${hl("equipment")}`}>Equipment</th><th className={`num ${hl("subcontract")}`}>Subcontract</th>
                <th className="num">Direct cost</th><th className={`num ${hl("overhead")}`}>Overhead</th><th className="num">OH %</th>
                <th className={`num ${hl("profit")}`}>Profit</th><th className="num">Profit %</th><th className="num">Selling</th><th className="num">Man-hours</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <tr key={d.discipline}>
                  <td><span className="swatch" style={{ background: DISC_COLOR[d.discipline] ?? OTHER }} />{d.discipline}</td>
                  <td className="num">{fmt(d.item_count)}</td>
                  <td className="num" title={Object.entries(d.qty_by_unit).map(([u, q]) => `${fmt(q)} ${u}`).join(", ")}>{fmt(d.boq_qty)}</td>
                  <td className={`num ${hl("material")}`}>{fmt(d.material)}</td><td className={`num ${hl("labour")}`}>{fmt(d.labour)}</td>
                  <td className={`num ${hl("equipment")}`}>{fmt(d.equipment)}</td><td className={`num ${hl("subcontract")}`}>{fmt(d.subcontract)}</td>
                  <td className="num">{fmt(d.direct_cost)}</td><td className={`num ${hl("overhead")}`}>{fmt(d.overhead)}</td><td className="num">{pct(d.overhead_pct)}</td>
                  <td className={`num ${hl("profit")}`}>{fmt(d.profit)}</td><td className="num">{pct(d.profit_margin_pct)}</td><td className="num"><b>{fmt(d.selling)}</b></td>
                  <td className="num">{d.manhours === null ? <span className="na" title="Not given in approved documents">n/a</span> : fmt(d.manhours)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td>Total</td><td className="num">{fmt(k.item_count)}</td><td />
                <td className="num">{fmt(k.material)}</td><td className="num">{fmt(k.labour)}</td><td className="num">{fmt(k.equipment)}</td><td className="num">{fmt(k.subcontract)}</td>
                <td className="num">{fmt(k.direct_cost)}</td><td className="num">{fmt(k.overhead)}</td><td className="num">{pct(k.overhead_pct)}</td>
                <td className="num">{fmt(k.profit)}</td><td className="num">{pct(k.profit_margin_pct)}</td><td className="num">{fmt(k.selling)}</td><td className="num">{fmt(k.manhours)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p className="note">
          Direct = material + labour + equipment + subcontract · Selling = direct + overhead + profit · Overhead % = overhead ÷ direct · Profit % = profit ÷ selling × 100.
          “Total BOQ qty” adds quantities across mixed units; hover a value to see it by unit. Where a source bill covers several disciplines (e.g. a mechanical bill with plumbing, HVAC and fire fighting), its cost is split in proportion to the direct cost of its BOQ lines.
        </p>
      </Card>
    </div>
  );
}

function DisciplineCard({ d, cur, open, onToggle, hl }: { d: Rollup; cur: string; open: boolean; onToggle: () => void; hl?: string }) {
  const empty = !d.selling && !d.direct_cost && !d.item_count;
  const row = (label: string, v: string, key?: string) => (
    <div className={`dc-row ${key && hl === key ? "hl" : ""}`}><span>{label}</span><b>{v}</b></div>
  );
  return (
    <div className={`disc-card ${empty ? "empty" : ""}`} style={{ borderTopColor: DISC_COLOR[d.discipline] ?? OTHER }}>
      <div className="dc-head" onClick={onToggle}>
        <h4>{d.discipline}</h4>
        <div className="dc-sell">{money(d.selling, cur)}</div>
      </div>
      {empty ? (
        <div className="muted small">No approved data for this discipline.</div>
      ) : (
        <>
          {row("Direct cost", fmt(d.direct_cost))}
          {row("Overhead", `${fmt(d.overhead)} (${pct(d.overhead_pct)})`, "overhead")}
          {row("Profit", `${fmt(d.profit)} (${pct(d.profit_margin_pct)})`, "profit")}
          {row("Man-hours", d.manhours === null ? "n/a" : fmt(d.manhours))}
          {open && (
            <>
              {row("Material", fmt(d.material), "material")}
              {row("Labour", fmt(d.labour), "labour")}
              {row("Equipment", fmt(d.equipment), "equipment")}
              {row("Subcontract", fmt(d.subcontract), "subcontract")}
              {row("BOQ lines", fmt(d.item_count))}
              {row("Total BOQ qty", fmt(d.boq_qty))}
            </>
          )}
          <button className="link small" onClick={onToggle}>{open ? "Less" : "More"}</button>
        </>
      )}
    </div>
  );
}
