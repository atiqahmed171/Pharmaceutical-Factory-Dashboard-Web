// Excel and PDF report export. Reports reflect the current filters.
import { byDiscipline, costRows, fmt, leadClass, programme, riskRegister, sumBy, tadLines, tadTotals } from './calc';
import type { DashboardData, Filters } from './types';

type Cell = string | number | null;
interface Sheet { name: string; head: string[]; rows: Cell[][]; widths?: number[] }

function filterLabel(d: DashboardData, f: Filters) {
  return `Building: ${f.building === 'ALL' ? 'All' : d.buildings[f.building] ?? f.building} | Floor: ${f.floor === 'ALL' ? 'All' : f.floor} | Discipline: ${f.discipline === 'ALL' ? 'All' : f.discipline}`;
}

const NA = 'Data unavailable – for review';

export function buildReport(d: DashboardData, f: Filters): Sheet[] {
  const rows = costRows(d, f);
  const disc = byDiscipline(rows);
  const prog = programme(d);
  const lines = tadLines(d, f);
  const t = tadTotals(lines);
  const rates = d.costBreakdown.rates['Prem'];
  const tot = (k: 'direct' | 'indirect' | 'profit' | 'selling') => sumBy(rows, (r) => r[k]);
  const discFilter = (x: string) => f.discipline === 'ALL' || x === f.discipline;

  return [
    {
      name: 'Summary',
      head: ['Metric', 'Value', 'Note'],
      widths: [38, 24, 70],
      rows: [
        ['Project', d.project.name, d.project.location],
        ['Filters', filterLabel(d, f), ''],
        ['Total direct cost (SAR)', tot('direct'), ''],
        ['Overhead (SAR)', tot('indirect'), `${((rates.indirectTotal ?? 0) * 100).toFixed(0)}% of direct`],
        ['Profit (SAR)', tot('profit'), `${((rates.profit ?? 0) * 100).toFixed(0)}% of direct + overhead`],
        ['Total selling price (SAR)', tot('selling'), ''],
        ['Estimated man-hours', sumBy(rows, (r) => r.manhours), rows.some((r) => r.manhours == null) ? 'Excludes bills with no man-hour data (mechanical) – for review' : ''],
        ['Specified duration (days)', prog.specDays, d.programme.specifiedSource],
        ['Estimated duration (days)', prog.estDays, `${d.programme.estimatedText} × 365/12`],
        ['Duration variance (days)', prog.variance, (prog.variance ?? 0) > 0 ? 'Delay' : 'Within specified duration'],
        ['Tender adjustment – additions (SAR)', t.additions, ''],
        ['Tender adjustment – omissions (SAR)', t.omissions, ''],
        ['Tender adjustment – net (SAR)', t.net, ''],
        ['Buildings', d.site.buildingsOnPlan.length, d.site.buildingsOnPlan.map((b) => `${b.code} ${b.name}`).join('; ')],
        d.site.floorsByBuilding
          ? ['Floors', d.costBreakdown.summary.numberOfFloors, Object.entries(d.site.floorsByBuilding).map(([b, fl]) => `${b}: ${fl.join(', ')}`).join('; ')]
          : ['Floors', d.costBreakdown.summary.numberOfFloors, 'Project level (CostBreakdown); per-building floors – ' + NA],
        d.site.offices != null ? ['Offices', d.site.offices, ''] : ['Offices', NA, 'Not stated in sources'],
        ['Total lot area (m²)', d.site.totalLotArea, d.site.source],
        ['Built-up area – site plan (m²)', d.site.builtUpArea, ''],
        ['Built-up area – cost basis (m²)', d.costBreakdown.summary.builtUpArea, d.dataFlags.some((x) => x.item === 'Built-up area') ? 'Differs from site plan – for review' : 'Gross floor area'],
      ],
    },
    {
      name: 'Cost by discipline',
      head: ['Discipline', 'Direct (SAR)', 'Overhead (SAR)', 'Profit (SAR)', 'Selling (SAR)', 'Man-hours'],
      widths: [28, 18, 18, 18, 18, 14],
      rows: disc.map((x) => [x.discipline, x.direct, x.indirect, x.profit, x.selling, x.manhours ?? NA]),
    },
    {
      name: 'Cost by bill',
      head: ['Bill', 'Discipline', 'Direct', 'Contingency', 'Site establishment', 'Site overhead', 'Office overhead', 'Overhead total', 'Profit', 'Selling', 'Man-hours', 'Basis'],
      widths: [36, 20, 14, 12, 12, 12, 12, 14, 14, 14, 12, 14],
      rows: rows.map((r) => [r.label, r.discipline, r.direct, r.contingency, r.siteEstablishment, r.siteOverhead, r.officeOverhead, r.indirect, r.profit, r.selling, r.manhours ?? NA, r.basis]),
    },
    {
      name: 'Scope - exclusions',
      head: ['No.', 'Price tag / assumption'],
      widths: [6, 120],
      rows: [...d.priceTags.map((p) => [p.no, p.text] as Cell[]), ...d.generalNotes.map((n) => [`GN-${n.no}`, n.text] as Cell[])],
    },
    {
      name: 'Brands',
      head: ['Ref', 'Discipline', 'Material', 'Specified', 'Proposed', 'Supplier', 'Status', 'Approval'],
      widths: [8, 12, 34, 40, 30, 26, 22, 50],
      rows: d.brandComparison.filter((b) => discFilter(b.discipline)).map((b) => [b.ref, b.discipline, b.material, b.specified ?? NA, b.proposed, b.supplier, b.status, b.approval]),
    },
    {
      name: 'High-risk items',
      head: ['ID', 'Category', 'Severity', 'Item', 'Reason', 'Cost impact (SAR)', 'Impact basis', 'Recommended action', 'Source'],
      widths: [8, 12, 10, 34, 60, 16, 34, 50, 30],
      rows: riskRegister(d).filter((r) => r.discipline === 'All' || discFilter(r.discipline)).map((r) => [r.id, r.category, r.severity, r.item, r.reason, r.costImpact ?? NA, r.impactBasis, r.action, r.source]),
    },
    {
      name: 'Long lead items',
      head: ['Ref', 'Discipline', 'Material', 'Manufacturer', 'Plan class', 'Lead time', 'Max days', '% of programme', 'Impact class'],
      widths: [8, 12, 40, 30, 10, 14, 10, 12, 12],
      rows: d.submissionPlans.items.filter((p) => discFilter(p.discipline)).sort((a, b) => (b.leadMaxWeeks ?? 0) - (a.leadMaxWeeks ?? 0)).map((p) => {
        const days = p.leadMaxWeeks != null ? Math.round(p.leadMaxWeeks * 7) : null;
        return [p.ref, p.discipline, p.material, p.manufacturerText, p.longShort, p.leadTimeText ?? NA, days, days != null ? `${Math.round((days * 100) / prog.specDays)}%` : NA, leadClass(p)];
      }),
    },
    {
      name: 'Quantity variance',
      head: ['Bill', 'Item', 'Description', 'Unit', 'BOQ qty', 'Measured qty', 'Variance', 'Rate', 'Financial impact (SAR)'],
      widths: [28, 10, 70, 8, 12, 12, 12, 12, 16],
      rows: lines.map((l) => [l.billLabel, l.code, l.description, l.unit, l.boqQty ?? 'not in bill', l.measuredQty, l.adjQty, l.rate, l.amount]),
    },
    {
      name: 'Value engineering',
      head: ['ID', 'Discipline', 'Title', 'Original', 'Proposed', 'BOQ value affected (SAR)', 'Estimated saving', 'Implications', 'Recommendation', 'Source'],
      widths: [8, 14, 30, 50, 50, 16, 16, 50, 50, 30],
      rows: d.valueEngineering.filter((v) => discFilter(v.discipline)).map((v) => [v.id, v.discipline, v.title, v.original, v.proposed, v.valueAtStake ?? NA, v.estimatedSaving ?? NA, v.implications, v.recommendation, v.source]),
    },
    {
      name: 'Data flags',
      head: ['Priority', 'Area', 'Item', 'Detail'],
      widths: [10, 20, 40, 100],
      rows: d.dataFlags.map((x) => [x.severity === 'high' ? 'High' : 'Review', x.area, x.item, x.detail]),
    },
  ];
}

function download(blob: Blob, name: string) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
}

export async function exportExcel(d: DashboardData, f: Filters) {
  const ExcelJS = (await import('exceljs')).default;
  const wb = new ExcelJS.Workbook();
  wb.creator = 'Project dashboard';
  for (const s of buildReport(d, f)) {
    const ws = wb.addWorksheet(s.name.slice(0, 31), { views: [{ state: 'frozen', ySplit: 1 }] });
    ws.addRow(s.head);
    s.rows.forEach((r) => ws.addRow(r));
    const hdr = ws.getRow(1);
    hdr.font = { bold: true, color: { argb: 'FFFFFFFF' } };
    hdr.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF1D1D1F' } };
    s.head.forEach((_, i) => {
      const col = ws.getColumn(i + 1);
      col.width = s.widths?.[i] ?? 18;
      col.alignment = { wrapText: true, vertical: 'top' };
    });
    ws.eachRow((row, n) => {
      if (n === 1) return;
      row.eachCell((c) => {
        if (typeof c.value === 'number') c.numFmt = Number.isInteger(c.value) ? '#,##0' : '#,##0.00';
        if (c.value === NA) c.font = { color: { argb: 'FF9A5B00' }, italic: true };
      });
    });
    ws.autoFilter = { from: { row: 1, column: 1 }, to: { row: 1, column: s.head.length } };
  }
  const buf = await wb.xlsx.writeBuffer();
  download(new Blob([buf], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }), `${fileSlug(d)}-dashboard-report.xlsx`);
}

const fileSlug = (d: DashboardData) => (d.project.name ?? 'project').replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '');

async function logoDataUrl(d: DashboardData): Promise<string | null> {
  if (!d.project.logo) return null;
  try {
    const r = await fetch(d.project.logo);
    const b = await r.blob();
    return await new Promise((res) => { const fr = new FileReader(); fr.onload = () => res(fr.result as string); fr.readAsDataURL(b); });
  } catch { return null; }
}

export async function exportPdf(d: DashboardData, f: Filters) {
  const { jsPDF } = await import('jspdf');
  const autoTable = (await import('jspdf-autotable')).default;
  const doc = new jsPDF({ orientation: 'landscape', unit: 'pt', format: 'a4' });
  const logo = await logoDataUrl(d);
  const W = doc.internal.pageSize.getWidth();
  const header = (title: string) => {
    const x0 = logo ? 135 : 30;
    if (logo) doc.addImage(logo, 'JPEG', 30, 18, 90, 39);
    doc.setFontSize(15); doc.setTextColor(25);
    doc.text(title, x0, 36);
    doc.setFontSize(9); doc.setTextColor(102);
    doc.text(`${d.project.name} · ${filterLabel(d, f)} · generated ${new Date().toISOString().slice(0, 10)}`, x0, 50);
    doc.setDrawColor(200, 16, 46); doc.setLineWidth(2); doc.line(30, 64, W - 30, 64);
  };
  const sheets = buildReport(d, f);
  sheets.forEach((s, i) => {
    if (i > 0) doc.addPage();
    header(s.name === 'Summary' ? 'Pharmaceutical Factory Project – Executive Summary' : s.name);
    const maxRows = s.name === 'Quantity variance' ? 200 : 500;
    autoTable(doc, {
      startY: 74,
      head: [s.head],
      body: s.rows.slice(0, maxRows).map((r) => r.map((c) => (typeof c === 'number' ? fmt(c, Number.isInteger(c) ? 0 : 2) : c ?? ''))),
      styles: { fontSize: 7.5, cellPadding: 3, overflow: 'linebreak' },
      headStyles: { fillColor: [29, 29, 31], textColor: 255 },
      alternateRowStyles: { fillColor: [247, 248, 250] },
      margin: { left: 30, right: 30, top: 74 },
      didParseCell: (h) => { if (h.cell.raw === NA) { h.cell.styles.textColor = [154, 91, 0]; h.cell.styles.fontStyle = 'italic'; } },
    });
    if (s.rows.length > maxRows) {
      doc.setFontSize(8); doc.setTextColor(102);
      doc.text(`Showing ${maxRows} of ${s.rows.length} rows – full list in the Excel export.`, 30, doc.internal.pageSize.getHeight() - 20);
    }
  });
  doc.save(`${fileSlug(d)}-dashboard-report.pdf`);
}
