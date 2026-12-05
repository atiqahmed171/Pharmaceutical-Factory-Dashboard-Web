# Pharmaceutical Factory Project – Interactive Dashboard

Executive dashboard and tender-evaluation platform for the **AQUAT Makkah Factory 2132** project
(MODON Industrial City, Makkah). Built with React + TypeScript + Vite; charts with Recharts;
Excel export with ExcelJS and PDF export with jsPDF.

## Cost Management Platform (multi-user web app)

`app/` holds a full web application built on this dashboard: document upload with AI extraction,
review and approval, revision comparison, role-based access, audit log, Excel/PDF reports and
Docker deployment. See [app/README.md](app/README.md).

## Tabs

| Tab | Content |
|---|---|
| Main Dashboard | Cost by discipline (direct, overhead, profit, selling), overhead & profit rates and values, man-hours, 375-day specified vs estimated duration, project details and areas, tender adjustment summary (additions / omissions / net), cost by bill |
| 1 · Scope of Work | Priced work sections per discipline (inclusions), exclusions and assumptions, general responsibilities |
| 2 · Specified vs Proposed Brands | Submission-plan manufacturers checked against the preferred manufacturers list; deviations and approval requirements |
| 3 · High-Risk Items | Commercial, technical and contractual risk register with reason, cost impact and recommended action |
| 4 · Long Lead Items | Lead time per material from the electrical and mechanical submission plans, programme impact class |
| 5 · Quantity & Cost Analysis | BOQ vs measured quantities (tender adjustment sheets), variances, additions and omissions with financial impact |
| 6 · Value Engineering | Original vs proposed solutions, BOQ value affected, implications, recommendations |
| Data Review | Every value that is missing or inconsistent in the sources, plus a reconciliation of BOQ items against the summary sheets |

Filters (building, floor, discipline) apply across the dashboard. **Excel report** and **PDF report**
export the full report for the current filters.

## No assumed data

All numbers are read from the documents in `source-data/` or computed from them in the browser
(`src/calc.ts`). Anything not in the sources is shown as **"Data unavailable – for review"** and listed
on the Data Review tab (e.g. number of offices, mechanical man-hours, start date, VE savings).

## Updating the data

```bash
pip install openpyxl python-docx        # LibreOffice (soffice) is also needed to read the .doc list
python3 scripts/extract_data.py          # source-data/ -> public/data/dashboard-data.json
```

- `scripts/extract_data.py` reads the bill workbook (CostBreakdown, BILL SUMMARY, TAD Summary, all priced
  and tender-adjustment sheets), the mechanical R4 take-offs, the mechanical submission plan and the
  preferred manufacturers list.
- `scripts/manual_inputs.py` holds the values transcribed by hand from the PDFs (electrical submission
  plan, site-plan land utility schedule), the plan-item → preferred-list mapping and the VE register.

Replace a file in `source-data/`, re-run the script, and the dashboard updates.

## Running locally

```bash
npm install
npm run dev        # http://localhost:5173
npm run build      # static site in dist/
```

`.github/workflows/pages.yml` publishes the built site to GitHub Pages on every push to `main`
(enable Pages with source "GitHub Actions" in the repository settings).

## Claude plugin

`plugins/pharma-dashboard` is a Claude Code plugin that shows the sample-data dashboard in a pane beside the chat (`/pharma-dashboard`). Install it with:

```
/plugin marketplace add atiqahmed171/pharmaceutical-factory-dashboard-web
/plugin install pharma-dashboard@pharma-dashboard-marketplace
```
