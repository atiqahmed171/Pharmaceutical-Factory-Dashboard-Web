# Project Cost Management Platform

A multi-user web application for project cost estimation and management, with document upload and
AI-assisted data extraction. Every figure on the dashboards comes from **approved** documents only.

```
Upload → Recognition → Extraction → Validation → Review / Approval → Database → Calculation → Dashboard → Reports
```

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy (SQLite by default, PostgreSQL via `DATABASE_URL`).
- **Frontend**: React + TypeScript + Vite + Recharts (`app/web`), served by the backend in production.
- **AI**: the Claude API (`claude-opus-5-5` by default) reads PDFs, scanned pages, images and Word files.
  Spreadsheets in the tender-workbook or BOQ-table layout are parsed by rules first, with no AI needed.

## What it does

| Area | Features |
|---|---|
| Upload | Excel (.xlsx/.xlsm/.xls/.csv), PDF (text or scanned), Word (.docx/.doc), images. Several files at once. Duplicate files are detected by checksum. |
| Recognition | Document type is detected automatically (BOQ, revised BOQ, tender spec, quotation, price schedule, estimate, addendum, manhour schedule, programme, contract, award letter, client comments / PTC …) and can be corrected. |
| Extraction | Project, plot, building, discipline, BOQ division, item code, description, quantity, unit, rate, amount, material / labour / equipment / subcontract, direct cost, overhead, profit, selling price, manhours, duration and milestones. |
| Validation | Qty × rate ≠ amount, missing quantity / unit / rate, negative values, duplicates, M+L+E+S ≠ direct, selling below cost, unknown discipline, and totals that don't match the document's own stated totals. |
| Review | Extracted rows are shown for editing before approval. Reviewers approve or reject (with a comment). Approved records are locked; only an admin can override, with a reason, and every change is in the audit log. |
| Revisions | A new revision of a document is matched to the previous one by name (R0, R1, Rev 2 …) or chosen on upload. Added, deleted and modified items, quantity and rate changes, cost impact and variation % are shown, and approval supersedes the earlier revision. History is kept. |
| Dashboards | KPIs, discipline breakdown, plot / building / division analysis, quantities, programme (contractual vs estimated duration, milestones, manpower), with filters for plot, building, discipline, division, document type and cost category. |
| Insights | Rule checks (rate outliers, missing data, quotation vs estimate, budget and programme variance…) plus Claude findings. Every finding cites the item or document it is based on and never changes data. |
| Reports | Excel workbook (with live formulas) and PDF for the current filters. |
| Admin | Users and roles, multiple projects, audit log, one-click backup (database + uploaded files). |

### Roles

| Role | Can |
|---|---|
| Viewer | View dashboards, export reports |
| Estimator | + upload documents, edit extractions, run insights, edit milestones |
| Reviewer | + approve / reject documents, set commercial values (OH %, profit %, budget, contractual duration) |
| Admin | + manage users and projects, override locked records, delete documents, backups |

### Formulas

| Value | Formula |
|---|---|
| Direct cost | Material + Labour + Equipment + Subcontract |
| Selling price | Direct cost + Overhead + Profit |
| Profit margin % | Profit ÷ Selling price × 100 |
| Variation % | (Revised − Previous) ÷ Previous × 100 |
| Duration variance | Estimated (actual required) duration − Contractual duration |

### AQUAT Makkah data and the 375-day duration

`python -m server.seed --documents --approve` loads the tender files in `../source-data` into project
**AQUAT-2132**. The approved totals match the workbook: direct cost SAR 114,618,374, selling price
SAR 177,314,624.80, overhead 19 %, profit SAR 40,918,760 (margin 23.1 %), 411,631 manhours.

The contractual duration starts at **375 days (from the brief) and is marked unverified**. The tender
workbook's CostBreakdown sheet says **10 months (≈ 304 days)**, so the programme page shows a −70.8 day
variance and a flag until a contract or award letter is approved, or a reviewer confirms the value in Settings.

Mechanical manhours and the material / labour split for some bills are not in the source files and are
shown as "n/a", not estimated.

## Run locally

Requires Python 3.11+ and Node 20+.

```bash
cd app
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...            # optional: without it, rule-based extraction only
python -m server.seed --documents --approve --demo-users
uvicorn server.main:app --reload        # API on :8000

cd web && npm install && npm run dev    # UI on :5173, proxies /api to :8000
```

The admin password is printed by the seed (and saved to `app/data/initial-credentials.txt`) unless you
set `ADMIN_EMAIL` / `ADMIN_PASSWORD`. To serve the built UI from the API instead, run `npm run build` in
`app/web` and open http://localhost:8000.

Tests: `cd app && python -m pytest server/tests` and `cd app/web && npx tsc --noEmit`.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | – | Enables Claude extraction for PDFs, scans, images and Word files, and AI insights |
| `ANTHROPIC_MODEL` | `claude-opus-5-5` | Model used for extraction and insights |
| `AI_ENABLED` | `auto` | `false` turns AI off even when a key is set |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | `admin@example.com` / random | First admin account (created once) |
| `SECRET_KEY` | generated in `DATA_DIR` | Signs session tokens. Set it explicitly in production |
| `DATABASE_URL` | SQLite in `DATA_DIR` | e.g. `postgresql://user:pass@host/db` |
| `DATA_DIR` | `app/data` (`/data` in Docker) | Database, uploads and backups |
| `COOKIE_SECURE` | `false` | Set `true` behind HTTPS |
| `TOKEN_HOURS` | `12` | Session length |
| `MAX_UPLOAD_MB` | `60` | Upload size limit per file |
| `STORE_FILES_IN_DB` | `auto` (on with PostgreSQL) | Also keep uploaded files in the database, for hosts without a persistent disk |
| `EXTRACT_WORKERS` | `2` | Documents processed at the same time (use `1` on 512 MB plans) |
| `SEED_DOCUMENTS` | `false` (`true` in compose / Render) | Docker only: import and approve the AQUAT files on first start |

## Deploy

The repository root has a `Dockerfile` that builds the UI and the API into one container. Keep
`/data` on a persistent volume.

**Any server with Docker**

```bash
ADMIN_EMAIL=you@company.com ADMIN_PASSWORD='a-strong-password' ANTHROPIC_API_KEY=... \
SECRET_KEY=$(openssl rand -hex 32) COOKIE_SECURE=true docker compose up -d --build
```

Put it behind HTTPS (Caddy, nginx, or your cloud load balancer).

**Render, free** (`render.yaml`)

1. Create a free PostgreSQL database at [neon.com](https://neon.com) (sign up → New project → copy the
   connection string that starts with `postgresql://`). Neon's free database does not expire.
2. In [Render](https://dashboard.render.com) sign up with GitHub, then New → Blueprint → choose this
   repository and the branch that holds `app/`.
3. Paste the values Render asks for: `DATABASE_URL` (the Neon string), `ADMIN_EMAIL`, `ADMIN_PASSWORD`,
   and `ANTHROPIC_API_KEY` (optional; leave empty for rule-based extraction only). Click Apply.
4. The first build and start take about 10 minutes (it imports the AQUAT tender files). The site is then at
   `https://project-cost-platform.onrender.com` (or the name Render shows).

Free-plan limits: the service sleeps after 15 minutes without visits and takes about a minute to wake;
512 MB of memory (enough for the AQUAT files, processed one at a time); no persistent disk, so the database
and every uploaded file are kept in PostgreSQL instead. For always-on hosting switch the plan to Starter.

**Other platforms** (Railway, Fly.io, Azure App Service, AWS App Runner / ECS, Google Cloud Run): deploy
the Dockerfile and attach a persistent volume at `/data`, or set `DATABASE_URL` to a managed PostgreSQL
and mount a volume for uploads.

## Security and backup

- Passwords are hashed with bcrypt. Sessions use an HttpOnly cookie; state-changing requests also need
  an `X-Requested-With` header (CSRF guard). Repeated failed logins are throttled.
- Approved records cannot be changed without an admin override and a reason; every create, edit,
  approval and override is written to the audit log.
- Admin → Backup downloads a consistent copy of the database plus all uploaded files. Schedule it, or
  snapshot the `/data` volume / PostgreSQL database with your host's backup tool.
- Documents are sent to the Claude API only when `ANTHROPIC_API_KEY` is set.
