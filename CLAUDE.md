# CLAUDE.md — Diabetes Readmission Project

Final group project for the **Data Storage and Management** course (lưu trữ và quản trị dữ liệu), **Topic 1: Statistics application in medicine — clinical and epidemiological data analysis** (statistical tests, sample size, data collection methods, regression, missing data, correlated data, efficiency of treatment).

Full plan: `documents/` (removed; will be recreated). Respond in English.

Run everything: `python run_all.py` (Python 3.11 venv in `.venv`, `requirements.txt`). Dashboard: `streamlit run dashboard/app.py`. See `README.md` for the file map.

## Course requirements (grading criteria)
1. Define a practical problem, intended users and their needs; check data availability, quality and coverage.
2. Apply a standard data management process: collection, cleaning, integration, storage, quality assurance.
3. Analyze and visualize. **Every chart/dashboard must state: who uses it, what question it answers, what decision it supports.** Charts alone are not enough.

## Dataset
- **Diabetes 130-US Hospitals for Years 1999–2008** (UCI #296, doi:10.24432/C5230J).
- 101,766 inpatient encounters of diabetic patients, 130 US hospitals; extracted from the Health Facts (Cerner) EHR warehouse.
- Files: `data/raw/diabetic_data.csv`, `data/raw/IDS_mapping.csv`.
- Reference paper: Strack et al. (2014), *Impact of HbA1c Measurement on Hospital Readmission Rates*, BioMed Research International (PMC3996476). Use it as the benchmark.

## Problem statement
**Association between prior-year hospital admissions and 30-day readmission among patients with diabetes.**
"Among patients with diabetes admitted to hospital, is the number of inpatient admissions in the previous 12 months associated with readmission within 30 days of discharge, after adjusting for patient, admission and discharge characteristics?"

- Exposure: `number_inpatient`, grouped 0 (reference) / 1 / 2 / ≥3. Outcome: `readmit_30`.
- Analysis (`analysis/main_table.py`) computes ONE table and nothing else: for each exposure group, early readmissions / total encounters, rate, crude OR (95% CI), adjusted OR (95% CI), plus a total row.
  - Sample: all cleaned encounters (n = 99,340).
  - Logistic regression (statsmodels); adjusted OR = adjusted for age (10-year bands, `age`).
  - 95% CI: cluster-robust standard errors by patient (`patient_nbr`).
  - Output: `results/main_table.csv`, `results/main_table.md` (English).
- Do not add analyses beyond what the user specifies. Visualization (`viz/`) and the report (`report/`) were removed and will be rebuilt following the user's instructions.

Users: hospital quality manager · discharge team / clinician · diabetes care lead.

## Key data decisions (do not change without team agreement)
- Outcome: `readmitted == "<30"` → 1, else 0.
- `?` = missing. `weight` (~97% missing) is dropped. `payer_code`, `medical_specialty` get a "Missing" category (and MICE in sensitivity analysis).
- **Remove encounters with discharge_disposition_id in {11, 13, 14, 19, 20, 21}** (expired / hospice — cannot be readmitted).
- Remove `gender == "Unknown/Invalid"`.
- `A1Cresult` and `max_glu_serum`: "None" means **not measured** — keep as its own category; it is the exposure, not missing data.
- Drop constant columns (e.g., `examide`, `citoglipton`).
- ICD-9 `diag_1/2/3` → disease groups using Strack 2014 ranges (circulatory 390–459, 785; respiratory 460–519, 786; digestive 520–579, 787; diabetes 250.xx; injury 800–999; musculoskeletal 710–739; genitourinary 580–629, 788; neoplasms 140–239; other).
- Repeated encounters per `patient_nbr` → correlated data; handle with first-encounter subset and GEE.
- All percentages quoted from memory in the plan (≈) must be replaced by numbers computed from the data.

## Team (3 pairs × 2)
- **Pair A — Data Engineering** (`pipeline/`): profiling, data lake zones, integration (IDS mapping, ICD-9 groups, drug classes), cleaning, quality rules + report, DuckDB star schema, feature engineering.
  Hands over: `data/curated/encounters.parquet`, `data/warehouse.duckdb`, `docs/data_dictionary.md`, quality report.
- **Pair B — Statistics** (`analysis/`): `main_table.py`, the main results table (crude and age-adjusted ORs by prior-year admissions).
  Hands over: `results/main_table.csv`, `results/main_table.md`.
- **Pair C — Visualization & Communication** (`viz/`, `dashboard/`, `report/`): personas, EDA, charts, Streamlit dashboard on the star schema, storytelling slide, final report assembly.

Handoffs: A → B (curated data), A → C (star schema, quality figures), B → C (result CSVs). Cross-review: A reviews B, B reviews C, C reviews A.

## Repository layout
```
data/
  raw/        # original files, never modified
  cleaned/    # typed, decoded Parquet
  curated/    # analysis-ready Parquet
  warehouse.duckdb
pipeline/     # Pair A: 01_profile.py, 02_integrate.py, 03_clean.py, 04_quality.py, 05_load_star.py, 06_features.py
analysis/     # Pair B: main_table.py
results/      # Pair B output: main_table.csv, main_table.md
dashboard/    # Pair C Streamlit app (app.py)
(viz/, report/ removed; to be rebuilt)
docs/         # data dictionary, schema diagram, OLAP examples, quality/ reports
(documents/ removed; will be recreated)
Dockerfile          # multi-stage: base (pipeline), dev (+JupyterLab), dashboard (Streamlit)
docker-compose.yml  # services: pipeline, dashboard, jupyter (profile dev), nifi (profile nifi)
.dockerignore
```

## Deployment (Docker)
Everyone runs the same environment through Docker; no local Python setup needed.

| Command | What it does | Who |
|---|---|---|
| `docker compose build` | Build images from `requirements.txt` | everyone |
| `docker compose run --rm pipeline` | Runs `pipeline/0*.py` in order: raw → cleaned → curated → `data/warehouse.duckdb` | Pair A |
| `docker compose --profile dev up -d jupyter` | JupyterLab at http://localhost:8888 (mounts `analysis/`, `viz/`, `data/`, `results/`) | Pair B, C |
| `docker compose up -d dashboard` | Streamlit dashboard at http://localhost:8501 | Pair C / demo |
| `docker compose --profile nifi up -d nifi` | Optional Apache NiFi at https://localhost:8443/nifi (user `admin`, password from `NIFI_PASSWORD` in `.env`, ≥12 chars) | Pair A |

Rules:
- `data/` and `results/` are **volumes**, never copied into images (see `.dockerignore`).
- The dashboard mounts `data/` read-only: open DuckDB with `duckdb.connect("data/warehouse.duckdb", read_only=True)`.
- Paths in code are relative to `/app` (the repo root), e.g. `data/raw/diabetic_data.csv`.
- Pipeline scripts must be idempotent (re-running overwrites outputs) and exit non-zero on failure.
- Adding a library: add it to `requirements.txt`, then `docker compose build`.
- Never commit `.env`.
- For the final demo: `docker compose run --rm pipeline && docker compose up -d dashboard` must work on a clean clone with only `data/raw/` filled in.

## Star schema (DuckDB)
- `fact_encounter`(encounter_id, patient_key, admission_key, discharge_key, diagnosis_key, specialty_key, time_in_hospital, num_lab_procedures, num_procedures, num_medications, number_outpatient, number_emergency, number_inpatient, number_diagnoses, a1c_result, max_glu_serum, med_change, diabetes_med, readmit_30)
- Dimensions: `dim_patient`, `dim_admission` (type, source), `dim_discharge`, `dim_diagnosis` (ICD-9 group), `dim_medication` (drug → class), `dim_specialty`.

## Tools & conventions
- Python 3.11 (inside Docker, `python:3.11-slim`). Libraries: pandas, pyarrow, duckdb, ydata-profiling, missingno, pandera, scipy, statsmodels, scikit-learn, matplotlib, seaborn, plotly, streamlit. OpenRefine for categorical clean-up; Apache NiFi optional.
- Use **statsmodels** for inferential models (ORs + CIs), not scikit-learn accuracy metrics.
- Scripts must run end to end from `data/raw/`: `python pipeline/01_profile.py` … `06_features.py`.
- Set random seeds (42) for MICE, matching and any splits.
- `data/` is committed to git (raw, cleaned, curated Parquet and `warehouse.duckdb`). Rerun the pipeline and commit again when the data change.
- Report effect sizes and 95% CIs, not only p-values. Treatment-efficiency results are **associations**, not causal claims.

## Visualization rules (from course lectures)
- Position on a common axis for rates; sort bars by value; direct labels instead of legends.
- Always show uncertainty (CIs) for estimated rates and ORs.
- Colour only to highlight; colour-blind-safe palette (Okabe–Ito / ColorBrewer).
- No pie charts for many categories; no map (dataset has no hospital location — state this in the report).
- Each figure caption: **User · Question · Decision**.

## Planned visuals
To be defined by the user (the earlier figure list was removed together with `viz/` and `report/`).
