# Biomedical Equipment Maintenance Report Generator

A FastAPI + SQLite + Playwright pipeline that queries synthetic biomedical equipment maintenance data, renders a real A4 PDF report, stores the report artifact, and serves it through an API link.

> **Predecessor project.** This synchronous pipeline is continued in [healthcare-report-job-queue](https://github.com/arapkirui513-hub/healthcare-report-job-queue), which runs the same report generation as FastAPI + Inngest background jobs with retries, idempotency and failure handling. Start there for the current version.

## PDF Preview

![Generated PDF report preview](report-preview.png)

## Pipeline

```text
Query → Render → Store → Serve
```

## Stack

- Python 3.14 (tested version)
- FastAPI
- SQLite
- Playwright
- Google Chrome
- Pydantic

## Project Structure

```text
biomedical-report-generator/
├── main.py
├── seed.py
├── report_queries.py
├── render.py
├── README.md
├── .gitignore
├── report.db
└── reports/
```

`report.db` and `reports/` are local runtime artifacts and are excluded from Git.

---

## Dataset

The project uses a deterministic synthetic dataset of **200 biomedical equipment maintenance reports**.

The dataset represents maintenance records for demonstration and reporting purposes. It is **not production hospital data** and should not be interpreted as measured clinical or operational statistics.

The seed script clears the existing `maintenance_reports` table before inserting the 200 records. Re-running the seed therefore keeps the dataset at 200 rows.

### Seed the database

```powershell
python seed.py
```

Expected output:

```text
Seeded 200 synthetic maintenance_reports rows into report.db
```

Independent row-count verification:

```powershell
python -c "import sqlite3; c=sqlite3.connect('report.db'); print(c.execute('SELECT COUNT(*) FROM maintenance_reports').fetchone()[0]); c.close()"
```

Expected:

```text
200
```

---

## Setup

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

### Playwright browser configuration

The renderer launches the system-installed Google Chrome through Playwright's:

```python
channel="chrome"
```

configuration.

Google Chrome must be installed on the machine running the application.

The project uses this configuration instead of Playwright's bundled Chromium because the Chromium download timed out during development.

---

## Run the API

Start the FastAPI application:

```powershell
uvicorn main:app --reload
```

The API runs at:

```text
http://127.0.0.1:8000
```

### Health check

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

Expected:

```json
{
  "status": "ok"
}
```

---

# Report Generation

## Generate a report

Send a POST request to:

```text
POST /reports
```

PowerShell:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/reports `
  -ContentType "application/json"
```

The endpoint returns the report ID and a link to the PDF.

Example:

```json
{
  "id": 6,
  "file": "/reports/6/file"
}
```

The generated PDF is stored as:

```text
reports/6.pdf
```

PDF bytes are not returned inside the JSON response.

---

## Report metadata

Retrieve report metadata using:

```text
GET /reports/{id}
```

Example:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/reports/6
```

Response:

```json
{
  "id": 6,
  "created_at": "2026-09-17",
  "file": "/reports/6/file"
}
```

---

## Download the PDF

The generated PDF is served through:

```text
GET /reports/{id}/file
```

Example:

```powershell
Invoke-WebRequest `
  -Uri http://127.0.0.1:8000/reports/6/file `
  -OutFile reports\downloaded-6.pdf
```

The file endpoint returns the actual PDF artifact.

The API uses a **store-and-link** design:

```text
JSON response
    ↓
report ID + file URL
    ↓
GET /reports/{id}/file
    ↓
PDF artifact
```

---

# Report Contents

The generated A4 report contains:

- Total maintenance reports
- Average confidence
- Top five equipment types
- Urgency breakdown
- Full maintenance-report detail table
- Equipment type
- Issue type
- Urgency
- Assigned team
- Confidence
- Created timestamp

The full detail table contains all 200 synthetic maintenance records.

The PDF uses:

- A4 page format
- Print backgrounds
- Repeating table headers
- Rows kept together across page breaks

The generated report spans multiple pages.

---

# Stage 2 Aggregations

The reporting query layer produces four required aggregations:

1. Total maintenance reports
2. Average confidence
3. Top five equipment types
4. Urgency breakdown

Verified output from the 200-record dataset:

| Metric | Result |
|---|---:|
| Total reports | 200 |
| Average confidence | 0.884 |

### Top equipment types

| Equipment type | Reports |
|---|---:|
| patient_monitor | 42 |
| infusion_pump | 42 |
| ventilator | 35 |
| dialysis_machine | 24 |
| defibrillator | 18 |

### Urgency breakdown

| Urgency | Reports |
|---|---:|
| critical | 16 |
| high | 41 |
| normal | 82 |
| low | 61 |

The urgency counts sum to the total of 200 reports.

---

# Stage 3 - HTML to PDF

The report is generated through the following pipeline:

```text
SQLite data
    ↓
Report aggregations
    ↓
HTML template
    ↓
Playwright + Google Chrome
    ↓
A4 PDF
```

The renderer uses Playwright to load the generated HTML and create the PDF.

The detailed report table is intentionally long enough to span multiple pages.

The table uses a repeating `<thead>` and prevents individual rows from being split across pages.

---

# Stage 4 - Synchronous Report Generation

The core report endpoint runs synchronously:

```text
POST /reports
      ↓
Query
      ↓
Render
      ↓
Store
      ↓
Serve
```

The report ID is reserved in SQLite before rendering so that the generated filename can use the database ID:

```text
reports/<id>.pdf
```

After successful PDF generation, the stored path is written back to the `reports` table.

If generation fails, the temporary database record and generated file are cleaned up.

### Reports table

```sql
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT,
    created_at TEXT NOT NULL
);
```

The `reports` table stores report metadata and the filesystem path to the generated PDF.

Background jobs are not required for the core implementation.

---

# Stage 5 - Idempotency

The report endpoint implements same-day idempotency.

A normal request checks whether a report already exists for the current day.

If a report already exists, the existing report is returned instead of generating another report.

### Same-day request

```text
POST /reports
        ↓
Existing report for today
        ↓
HTTP 200
        ↓
Existing report returned
```

### Force regeneration

A new report can be explicitly requested with:

```json
{
  "force": true
}
```

PowerShell:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/reports `
  -ContentType "application/json" `
  -Body '{"force":true}'
```

This returns HTTP 201 with a new report ID.

### Verified test runs

The idempotency behaviour was tested in two separate runs.

#### First run

```text
POST /reports
→ HTTP 200
→ existing report ID 6
→ /reports/6/file

POST /reports
{"force":true}
→ HTTP 201
→ new report ID 7
→ /reports/7/file
```

#### Second run

The API was tested again on 2026-09-17 with the following results:

- Normal same-day POST returned HTTP 200 and reused report ID 7.
- Forced POST with {"force":true} returned HTTP 201 and created report ID 8.
- Generated artifacts 6.pdf, 7.pdf, and 8.pdf were each verified at 67,593 bytes.
- The reports table contained the corresponding database records and stored file paths.

---

# Verification Evidence

## Stage 1 - Dataset

The seed script was executed twice.

First run:

```text
Seeded 200 synthetic maintenance_reports rows into report.db
```

Independent database check:

```text
200
```

Second seed run:

```text
Seeded 200 synthetic maintenance_reports rows into report.db
```

Independent database check remained:

```text
200
```

This confirms that reseeding does not increase the dataset size.

## Stage 2 - Aggregations

Verified:

```text
Total reports: 200
Average confidence: 0.884
```

Urgency totals:

```text
critical: 16
high: 41
normal: 82
low: 61
```

The urgency breakdown sums to 200.

## Stage 3 - PDF

The renderer produced a five-page A4 PDF from the 200-row dataset.

Verified report artifact:

```text
reports/test.pdf
67,593 bytes
```

The PDF contains the summary sections and the full maintenance-report table.

## Stage 4 - API Generation

Report ID 6 was generated through:

```text
POST /reports
```

Verified artifact:

```text
reports/6.pdf
67,593 bytes
```

Metadata endpoint:

```text
GET /reports/6
```

Returned:

```json
{
  "id": 6,
  "created_at": "2026-09-17",
  "file": "/reports/6/file"
}
```

The PDF file endpoint was also verified successfully.

## Stage 5 - Idempotency

See [Verified test runs](#verified-test-runs) in the Stage 5 section above for both idempotency test runs.

---

# Database Schema

## `maintenance_reports`

The `maintenance_reports` table stores the synthetic maintenance records used by the reporting pipeline.

The records contain fields representing:

- Equipment type
- Issue type
- Urgency
- Assigned team
- Confidence
- Created timestamp

## `reports`

```sql
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT,
    created_at TEXT NOT NULL
);
```

The `reports` table stores generated report metadata and the filesystem path of each PDF.

---

# Error Handling

The API distinguishes between:

```text
Report not found
```

and:

```text
Report file missing on disk
```

If PDF generation fails, the application removes the temporary report database record and any partially generated PDF.

---

# Repository Hygiene

The following local artifacts are excluded from Git:

```text
.venv/
__pycache__/
*.pyc
report.db
reports/
```

Generated PDFs and the local SQLite database are runtime artifacts and are not committed to the repository.

---

# Background Jobs

The core implementation uses synchronous report generation as required for the main pipeline.

A background-job version is available in a separate repository: [healthcare-report-job-queue](https://github.com/arapkirui513-hub/healthcare-report-job-queue) runs this pipeline as Inngest background jobs with retries, idempotency and failure handling.

The current implementation focuses on the verified core pipeline:

```text
query → render → store → serve
```

---

# Project Status

Core PDF report-generation pipeline:

**Complete**

Verified stages:

- Stage 0 - Setup
- Stage 1 - Synthetic dataset
- Stage 2 - Aggregations
- Stage 3 - HTML to PDF
- Stage 4 - Store and serve
- Stage 5 - Idempotency
