# Diabetes 130-US Hospitals: 30-day readmission project

Final group project for the course *Data Storage and Management*, Topic 1: statistics in
medicine.

> **Association between prior-year hospital admissions and 30-day readmission among patients
> with diabetes.** Is the number of inpatient admissions in the previous 12 months associated
> with readmission within 30 days, after adjusting for patient, admission and discharge
> characteristics?

**Live demo:** https://hust-diabetes.streamlit.app (interactive dashboard)

**Main outputs**
- Main results table: [results/main_table.md](results/main_table.md) (numbers: [results/main_table.csv](results/main_table.csv))
- Figures and tables for the report (English labels), with an index: [viz/README.md](viz/README.md)
- Dashboard code: [dashboard/app.py](dashboard/app.py)
- Project rules: [CLAUDE.md](CLAUDE.md)

## Quick start

```bash
# 1. Python 3.11 environment
uv venv --python 3.11 .venv          # or: python3.11 -m venv .venv
source .venv/bin/activate
uv pip install -r requirements.txt   # or: pip install -r requirements.txt

# 2. Raw data: downloaded automatically from UCI by step 00 (checksum-verified)
#    into data/raw/ — or copy diabetic_data.csv and IDS_mapping.csv there yourself

# 3. Build the data, compute the results table, draw the figures
python run_all.py                    # = pipeline, analysis, viz
python run_all.py viz                # figures only (after pipeline + analysis)

# 4. Open the dashboard
streamlit run dashboard/app.py
```

## ETL Pipeline (Swagger UI + MinIO Versioning + PostgreSQL)

The repository includes an event-driven ETL service built with **FastAPI (Swagger)**, **MinIO** (versioned object storage), and **PostgreSQL** (SQL star-schema warehouse), while keeping `data/warehouse.duckdb` synced for the Streamlit dashboard.

### Start the full ETL stack with Docker Compose

```bash
docker compose up --build -d
```

Services started:
- **Swagger UI (ETL API)**: http://localhost:8000/docs
- **MinIO Console**: http://localhost:9001 (default credentials: `minioadmin` / `minioadmin`)
- **PostgreSQL**: `localhost:5432` (database `diabetes_dw`, user/password `diabetes` / `diabetes`)
- **Streamlit Dashboard**: http://localhost:8501

### End-to-end ETL flow

1. **Upload source CSVs via Swagger** — `POST /api/v1/sources/upload`
   - Submit `diabetic_data.csv` (and optionally `IDS_mapping.csv`, `version_tag`, `description`).
   - Validates required schema columns and saves a new immutable version in MinIO (`diabetes-datalake/raw/diabetic_data.csv`) with bucket versioning enabled + JSON manifest.
2. **Inspect saved versions** — `GET /api/v1/sources/versions`
   - Lists every MinIO `version_id`, checksum, size, tag, and timestamp.
3. **Trigger ETL event (MinIO → SQL)** — `POST /api/v1/etl/trigger` (or MinIO bucket webhook `POST /api/v1/etl/webhook/minio`)
   - Downloads the selected `version_id` (or latest) from MinIO.
   - Runs profiling (`01`), integration (`02`), cleaning (`03`), Pandera quality rules (`04`), and feature engineering (`06`).
   - Syncs processed `cleaned/` and `curated/` Parquet files back to MinIO.
   - Bulk-loads the Star Schema into **PostgreSQL** (`dim_*`, `fact_encounter`, `bridge_*`) and records run lineage in `etl_run`.
   - Syncs `data/warehouse.duckdb` (`sync_duckdb=true`) so the Streamlit dashboard reflects the latest load.
4. **Verify SQL warehouse & run audit** — `GET /api/v1/warehouse/summary` and `GET /api/v1/etl/runs`

## Online dashboard (Streamlit Community Cloud)

The dashboard is deployed at https://hust-diabetes.streamlit.app from this repository: branch `main`, main file
`dashboard/app.py`, Python 3.11. The cloud installs `dashboard/requirements.txt`
(dashboard packages only). `data/warehouse.duckdb` is committed, so the app
opens it directly. If it is missing, the app builds it on its first start: it
downloads the data from UCI, checks it against the checksums, then runs pipeline
steps 02, 03 and 05 (about one minute).

## How the project is organised

```
data/                      committed to git (raw, cleaned, curated, warehouse)
  raw/                     original CSV files, never modified
  cleaned/                 encounters_decoded.parquet (step 02), encounters_clean.parquet (step 03)
  curated/                 encounters.parquet (step 06), the input for all analyses
  warehouse.duckdb         star schema (step 05), the input for the dashboard

pipeline/  (Pair A: data engineering)
  common.py                paths, project rules (excluded discharge ids, seed), shared helpers
  groupings.py             category groupings shared by the star schema and the features
  lookups/                 reference tables we built: ICD-9 groups, drug classes
  sql/                     star schema DDL (DuckDB + PostgreSQL) + example OLAP queries
  minio_storage.py         versioned MinIO object storage client (raw / cleaned / curated zones)
  load_postgres.py         PostgreSQL star-schema bulk loader (COPY) + etl_run audit store
  etl_runner.py            event-driven ETL orchestrator (MinIO -> Transform -> PostgreSQL + DuckDB)
  00_download.py           download raw data from UCI (checksum-verified)
  01_profile.py            profile the raw data              -> docs/quality/profile_summary.md
  02_integrate.py          decode IDs, ICD-9 groups, drugs    -> data/cleaned/encounters_decoded.parquet
  03_clean.py              cleaning rules R1-R6              -> data/cleaned/encounters_clean.parquet
  04_quality.py            quality report + pandera rules     -> docs/quality/quality_report.md
  05_load_star.py          DuckDB star schema + OLAP examples -> data/warehouse.duckdb
  06_features.py           analysis variables + dictionary   -> data/curated/encounters.parquet

api/                       FastAPI Swagger service (upload to MinIO, trigger ETL to SQL, audit & verify)
  main.py                  Swagger endpoints (/api/v1/sources/upload, /api/v1/etl/trigger, etc.)
  schemas.py               Pydantic request/response models

docker-compose.yml         Full local ETL stack: MinIO + PostgreSQL + FastAPI Swagger + Streamlit
Dockerfile                 Container image for the ETL API, pipeline, and dashboard

analysis/  (Pair B: statistics)
  main_table.py            results table: crude and age-adjusted ORs by prior-year admissions
                           -> results/main_table.csv, results/main_table.md

viz/  (Pair C: figures and tables for the report)
  make_charts.py           runs the three parts below, checks the numbers, writes viz/README.md
  fig_data_quality.py      data before / after cleaning (missing values, sample flow, quality checks)
  fig_olap.py              star schema + roll-up, drill-down, slice, dice, drug class (DuckDB)
  fig_results.py           main table (Vietnamese), rates and event counts, forest plot
  vizkit.py                colours, Vietnamese number format, saving PNG/SVG/CSV/Markdown
  figures/                 PNG 300 dpi + SVG          tables/   CSV + Markdown

dashboard/app.py           (Pair C) Streamlit dashboard: main result, OLAP exploration, data quality
dashboard/requirements.txt packages for the cloud deployment
.streamlit/config.toml     Streamlit theme / settings
docs/                      data dictionary, star schema diagram, OLAP examples, quality reports
run_all.py                 runs every step in order
```

## Reading the code

- Every script starts with a docstring that says **what it does, what it reads, what it
  writes, and how to run it**. Read that first.
- Each step is a short `main()` built from small, named functions. One function does one
  thing, for example one cleaning rule.
- Rules that the team agreed on live in **one place**, `pipeline/common.py` and
  `pipeline/groupings.py`. To change a rule, change it there and rerun `python run_all.py`.
- Categorical variables are stored with their **reference level first**, so every regression
  uses the same baselines. The data dictionary lists them.
- All random steps use seed 42, so results are reproducible.

## Key results

All cleaned encounters (n = 99,340). From `python analysis/main_table.py`.

| Prior-year hospital admissions | Early readmissions / total encounters | Rate | Crude OR (95% CI) | Adjusted OR (95% CI) |
|---|---:|---:|---:|---:|
| 0 | 5,690 / 66,242 | 8.59% | 1.00 (reference) | 1.00 (reference) |
| 1 | 2,516 / 18,984 | 13.25% | 1.63 (1.55–1.71) | 1.61 (1.53–1.69) |
| 2 | 1,309 / 7,300 | 17.93% | 2.33 (2.18–2.48) | 2.30 (2.16–2.46) |
| ≥3 | 1,799 / 6,814 | 26.40% | 3.82 (3.55–4.11) | 3.83 (3.56–4.12) |
| Total | 11,314 / 99,340 | 11.39% | — | — |

Adjusted OR: adjusted for age (10-year bands). 95% CI: cluster-robust standard errors by patient.

## Status

- Report in LaTeX, Vietnamese and English: [report/latex/](report/latex/) (`report_vi.tex`, `report_en.tex`,
  shared `preamble.tex`). Built with XeLaTeX, e.g. `tectonic report/latex/report_vi.tex` ->
  [report/latex/report_vi.pdf](report/latex/report_vi.pdf), [report/latex/report_en.pdf](report/latex/report_en.pdf).
- Slides (26 slides / 20 minutes), Vietnamese and English: source in [report/slides/](report/slides/) and
  [report/slides_en/](report/slides_en/). PDFs built with `python report/slides/build_slides.py [vi|en|all]` ->
  `report/Slides_TaiNhapVien_DaiThaoDuong.pdf`, `report/Slides_Readmission_Diabetes_EN.pdf`. Editable PowerPoint
  with speaker notes: `python report/slides/build_pptx.py [vi|en|all]` -> the same names with `.pptx`. Speaker notes also in
  `report/slides/ghi_chu_thuyet_trinh.md` and `report/slides_en/speaker_notes.md`.
- `documents/` (project plan) will be recreated.
- The dashboard was rebuilt around the main question: tabs *Main result* (results/main_table.csv),
  *Explore by group* (slice / dice / roll-up / drill-down on the star schema), *OLAP queries* (the example
  queries of pipeline/sql/olap_examples.sql, run live, with charts) and *Data quality*.
