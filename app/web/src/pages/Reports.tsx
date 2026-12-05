import React from "react";
import { AppCtx, FilterBar, useDashboard } from "../App";
import { qs } from "../api";
import { Card, fmt } from "../ui";

export default function Reports() {
  const { project, filters, meta } = React.useContext(AppCtx);
  const dash = useDashboard();
  const q = qs(filters);
  const active = Object.entries(filters).filter(([, v]) => v);
  return (
    <div>
      <div className="page-head"><h1>Reports</h1></div>
      <FilterBar options={dash.data?.options} />
      <p className="muted">Reports use the filters above ({active.length ? active.map(([k, v]) => `${k.replace("_", " ")}: ${v}`).join(", ") : "whole project"}) and approved, current revisions only. Each download is recorded in the audit log.</p>
      <div className="grid-2">
        <Card title="Excel workbook">
          <p>Summary KPIs and flags; discipline, building, plot and division tables with live SUM and percentage formulas; all cost lines; approved BOQ lines; quantity variances; programme, manpower; AI insights; document register.</p>
          <a className="btn excel" href={`/api/projects/${project.id}/export.xlsx${q}`}>⬇ Download Excel report</a>
        </Card>
        <Card title="PDF management report">
          <p>Landscape report with the company logo: headline KPIs, cost by discipline (with overhead and profit percentages), cost by building, programme and milestones, flagged data, prioritised insights and the document register.</p>
          <a className="btn primary" href={`/api/projects/${project.id}/export.pdf${q}`}>⬇ Download PDF report</a>
        </Card>
      </div>
      {dash.data && (
        <Card title="Report preview: headline figures">
          <table className="table compact">
            <tbody>
              {[["Direct cost", dash.data.kpis.direct_cost], ["Overhead", dash.data.kpis.overhead], ["Profit", dash.data.kpis.profit], ["Selling price", dash.data.kpis.selling], ["Man-hours", dash.data.kpis.manhours]].map(([l, v]) => (
                <tr key={l as string}><td>{l}</td><td className="num">{fmt(v as number)}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="note">{dash.data.kpis.approved_documents} approved documents · {meta.ai_available ? "AI enabled" : "AI off"}</p>
        </Card>
      )}
    </div>
  );
}
