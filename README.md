# Diabetes 130-US Hospitals: 30-day readmission project

Final group project for the course *Data Storage and Management*, Topic 1: statistics in
medicine.

> Which diabetic inpatients are at high risk of 30-day readmission, and is in-hospital diabetes
> management (HbA1c testing, medication changes) associated with lower readmission?

**Live demo:** https://hust-diabetes.streamlit.app (interactive dashboard)

**Report (PDF):** [report/Diabetes_Readmission_Report.pdf](report/Diabetes_Readmission_Report.pdf)

**Main outputs**
- Report source: [report/report.md](report/report.md). Rebuild the PDF with `python report/build_pdf.py`.
- Figures: [viz/figures/](viz/figures/), with captions in [viz/captions.md](viz/captions.md)
- Dashboard code: [dashboard/app.py](dashboard/app.py)
- Slide outline: [report/slides.md](report/slides.md)
- Project rules: [CLAUDE.md](CLAUDE.md)
- Original plan: [documents/Diabetes130_Project_Plan.pdf](documents/Diabetes130_Project_Plan.pdf)

## Quick start

```bash
# 1. Python 3.11 environment
uv venv --python 3.11 .venv          # or: python3.11 -m venv .venv
source .venv/bin/activate
uv pip install -r requirements.txt   # or: pip install -r requirements.txt

# 2. Raw data: downloaded automatically from UCI by step 00 (checksum-verified)
#    into data/raw/ — or copy diabetic_data.csv and IDS_mapping.csv there yourself

# 3. Run everything (about 2 minutes)
python run_all.py                    # or one part: python run_all.py pipeline|analysis|viz

# 4. Open the dashboard
streamlit run dashboard/app.py
```

## Online dashboard (Streamlit Community Cloud)

The dashboard is deployed at https://hust-diabetes.streamlit.app from this repository: branch `main`, main file
`dashboard/app.py`, Python 3.11. The cloud installs `dashboard/requirements.txt`
(dashboard packages only). Because `data/` is not in git, the app builds the
warehouse itself on its first start: it downloads the data from UCI, checks it
against the checksums, then runs pipeline steps 02, 03 and 05. This takes about
one minute. After that it is cached.

## How the project is organised

```
data/                      NOT in git (share via Google Drive)
  raw/                     original CSV files, never modified
  cleaned/                 encounters_decoded.parquet (step 02), encounters_clean.parquet (step 03)
  curated/                 encounters.parquet (step 06), the input for all analyses
  warehouse.duckdb         star schema (step 05), the input for the dashboard

pipeline/  (Pair A: data engineering)
  common.py                paths, project rules (excluded discharge ids, seed), shared helpers
  groupings.py             category groupings shared by the star schema and the features
  lookups/                 reference tables we built: ICD-9 groups, drug classes
  sql/                     star schema DDL + example OLAP queries
  00_download.py           download raw data from UCI (checksum-verified)
  01_profile.py            profile the raw data              -> docs/quality/profile_summary.md
  02_integrate.py          decode IDs, ICD-9 groups, drugs    -> data/cleaned/encounters_decoded.parquet
  03_clean.py              cleaning rules R1-R6              -> data/cleaned/encounters_clean.parquet
  04_quality.py            quality report + pandera rules     -> docs/quality/quality_report.md
  05_load_star.py          DuckDB star schema + OLAP examples -> data/warehouse.duckdb
  06_features.py           analysis variables + dictionary   -> data/curated/encounters.parquet

analysis/  (Pair B: statistics; every script writes CSVs to results/)
  helpers.py               load data, confounder list, tidy OR table (model, term, OR, ci_low, ci_high, p)
  01_sample_size.py        power / sample size
  02_descriptive_tests.py  Table 1, chi-square, Mann-Whitney, effect sizes, rates with CIs
  03_regression.py         logistic (HbA1c x diagnosis), negative binomial
  04_missing_data.py       mechanism; complete-case vs Missing category vs MICE
  05_correlated_data.py    naive vs first encounter vs GEE
  06_treatment_effect.py   propensity score IPTW, balance (Love plot data)
  07_risk_model.py         risk model: AUC, calibration, cut-offs

viz/make_charts.py         (Pair C) all static figures -> viz/figures/, viz/captions.md
dashboard/app.py           (Pair C) Streamlit dashboard on the star schema (2 tabs)
dashboard/requirements.txt packages for the cloud deployment
.streamlit/config.toml     Streamlit theme / settings
report/                    report, slide outline
docs/                      data dictionary, star schema diagram, OLAP examples, quality reports
run_all.py                 runs every step in order
```

## Reading the code

- Every script starts with a docstring that says **what it does, what it reads, what it
  writes, and how to run it**. Read that first.
- Each step is a short `main()` built from small, named functions. One function does one
  thing: one cleaning rule, one test, one chart.
- Rules that the team agreed on live in **one place**, `pipeline/common.py` and
  `pipeline/groupings.py`. To change a rule, change it there and rerun `python run_all.py`.
- Categorical variables are stored with their **reference level first**, so every regression
  uses the same baselines. The data dictionary lists them.
- All random steps use seed 42, so results are reproducible.

## Key results (details in the report)

| Question | Answer |
|---|---|
| Readmission rate | 11.4% of encounters; 9.0% of first encounters (69,987 patients) |
| HbA1c testing | Linked to lower readmission in respiratory (OR 0.74), diabetes (0.80) and injury (0.60) admissions; not in circulatory |
| Medication change | No clear association after IPTW: OR 0.97 (0.91–1.04) |
| Strongest risk factors | Prior inpatient admissions (OR 1.41 per admission), discharge to another hospital or rehab (2.93) or to a care facility (1.80) |
| Risk model | AUC 0.66, well calibrated; flagging the top 20% catches 36% of readmissions |
