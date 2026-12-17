# Prior-year hospital admissions and 30-day readmission in patients with diabetes

**Data:** Diabetes 130-US Hospitals for Years 1999–2008 (UCI #296, doi:10.24432/C5230J), 101,766 inpatient encounters of patients with diabetes in 130 US hospitals.
**Benchmark:** Strack et al. (2014), *Impact of HbA1c Measurement on Hospital Readmission Rates*, BioMed Research International.

## 1. Summary

**Question.** Among patients with diabetes admitted to hospital, is the number of inpatient admissions in the previous 12 months associated with readmission within 30 days of discharge, after adjusting for age?

**Data and process.** Starting from 101,766 raw encounters, the team built a reproducible data management process:
- collection, with a checksum check;
- integration: decoding administrative codes, grouping ICD-9 codes and drug classes;
- cleaning: 6 logged rules;
- quality assurance: 4 quality dimensions and mandatory pandera rules;
- storage: a DuckDB star-schema warehouse.

The analysis sample has **99,340 encounters of 69,987 patients**.

**Main result.** The early (30-day) readmission rate is **11.39%** overall. It rises with the number of prior-year admissions: **8.59%** (0), **13.25%** (1), **17.93%** (2) and **26.40%** (≥3). After adjusting for age, encounters with ≥3 prior admissions have **3.83 times** the odds of early readmission of encounters with none (95% CI 3.56–4.12). Crude and adjusted ORs are almost identical, so age does not explain the association.

**What it means for users.** Prior-year admissions are known at discharge, easy to obtain and stratify risk clearly, so they can serve as a screening flag for extra follow-up after discharge. But about half of early readmissions (50.3%) still come from patients with no prior admission, so the flag cannot be the only criterion. This is an **observed association, not a causal effect**.

## 2. Problem, users and needs

### 2.1. The practical problem

Readmission within 30 days is a key quality indicator. It is costly for hospitals and patients, and often shows that the transition of care after discharge did not go well. Patients with diabetes are at high risk because of chronic disease, comorbidities and complex medication regimens. Follow-up resources after discharge (phone calls, transition nurses, early clinic visits) are limited. The hospital therefore needs a **simple criterion, available at discharge**, to choose who gets priority.

The number of inpatient admissions in the previous 12 months (`number_inpatient`) meets that need:
- it is already in the record;
- it needs no extra test;
- it is easy to explain to clinical staff.

### 2.2. Research question

> Among patients with diabetes admitted to hospital, is the number of inpatient admissions in the previous 12 months associated with readmission within 30 days of discharge, after adjusting for age?

| Element | Definition |
|---|---|
| Unit of analysis | One hospital encounter |
| Exposure | `number_inpatient` in 4 groups: 0 (reference), 1, 2, ≥3 |
| Outcome | `readmit_30` = 1 if `readmitted` = "<30", else 0 |
| Adjustment | Age in 10-year bands (`age`) |
| Model | Logistic regression (statsmodels); 95% CI from cluster-robust standard errors by patient (`patient_nbr`) |

### 2.3. Users and needs

| User | Need | Decision supported | Products for them |
|---|---|---|---|
| **Hospital quality manager** | Know which groups, units and discharge destinations concentrate early readmissions | Which unit or discharge process to review first | Table 4, Figures 6–8, dashboard tab *Explore by group* |
| **Discharge team / clinicians** | A simple criterion to identify high-risk patients at discharge | Who gets a phone call or an early follow-up visit | Table 4, Figure 8, tab *Main result* |
| **Diabetes care lead** | How strong and how reliable the association is | Whether to add prior-year admissions to the screening criteria | Figure 9 (forest plot), tab *Main result* |

### 2.4. Data: source, availability, quality and coverage

- **Source:** extracted from the Health Facts (Cerner) electronic health record warehouse and published on the UCI Machine Learning Repository. Two files: `diabetic_data.csv` (101,766 rows × 50 columns) and `IDS_mapping.csv`, the lookup table for admission type, admission source and discharge disposition codes.
- **Availability:** the exposure (`number_inpatient`), the outcome (`readmitted`) and age are present in every row, with no missing values.
- **Quality:** some variables are largely missing (weight 96.9%, medical specialty 49.1%, payer 39.6%). The variables of the main question are complete (section 3).
- **Coverage:** 130 US hospitals, 1999–2008. Only encounters of patients with diabetes, with a stay of 1–14 days and laboratory tests. The data have **no hospital identifier or location**, so hospitals cannot be compared and no map can be drawn. The data are old (before 2009), so apply the results to current practice with care.
- **Correlated data:** one patient can have several encounters (Figure 2), so observations are not independent. This is handled with cluster-robust standard errors (section 5).

## 3. Data management process

The process follows the standard steps: **collection → integration → cleaning → quality assurance → storage → analysis-ready data**. Each step is a separate Python script in `pipeline/`. The scripts can be re-run (each run overwrites the previous outputs) and stop with an error code if anything fails. Everything runs with one command, `python run_all.py`, or through Docker with `docker compose run --rm pipeline`.

| Step | Script | Input → output | Main work |
|---|---|---|---|
| 0. Collection | `00_download.py` | UCI → `data/raw/` | Download; verify SHA-256 so the files are exactly the originals |
| 1. Profiling | `01_profile.py` | raw → `docs/quality/profile_*` | Count missing, distinct and common values per column |
| 2. Integration | `02_integrate.py` | raw → `data/cleaned/encounters_decoded.parquet` | "?" → missing; data types; join `IDS_mapping`; ICD-9 groups; drug classes |
| 3. Cleaning | `03_clean.py` | decoded → `encounters_clean.parquet` | 6 rules R1–R6, each logged |
| 4. Quality | `04_quality.py` | before/after cleaning → `docs/quality/` | Measure 4 quality dimensions; mandatory pandera rules |
| 5. Storage | `05_load_star.py` | clean → `data/warehouse.duckdb` | Star schema, primary/foreign keys, example OLAP queries |
| 6. Preparation | `06_features.py` | clean → `data/curated/encounters.parquet` | Analysis variables, reference levels, data dictionary |

The data are organised in **data lake zones**:
- `raw/`: original files, never modified;
- `cleaned/`: typed, decoded and cleaned;
- `curated/`: ready for analysis;
- `warehouse.duckdb`: the warehouse that serves OLAP queries and the dashboard.

### 3.1. Collection and profiling of the raw data

**Table 1. Raw data summary**

| Item | Value | Note |
|---|---:|---|
| Encounters (rows) | 101,766 | |
| Patients (`patient_nbr`) | 71,518 | |
| Columns | 50 | |
| Duplicated `encounter_id` | 0 | |
| Fully duplicated rows | 0 | |
| `readmitted` = "<30" (readmitted within 30 days) | 11,357 | 11.16% |
| `readmitted` = ">30" (readmitted after 30 days) | 35,545 | 34.93% |
| `readmitted` = "NO" (not readmitted) | 54,864 | 53.91% |

Profiling shows **three different kinds of "missing"** that need different handling (Figure 1):

1. **True missing values** (recorded as "?"): weight (96.9%), admitting specialty (49.1%), payer (39.6%), race (2.2%), secondary diagnoses (≤1.4%).
2. **Administrative "unknown" codes**: the code exists in the lookup table, but its description is NULL / Not Mapped / Not Available. Seen in admission type (10.2%), admission source (6.9%), discharge disposition (4.6%) and gender (3 encounters).
3. **Tests not done** (value "None"): HbA1c (83.3%) and maximum serum glucose (94.7%). These are **not missing data**: they mean "not measured", so they are kept as a category of their own.

![Figure 1](../viz/figures/fig01_missing_raw.png)

*Figure 1. Missing values, 'unknown' codes and tests not done in the raw data (denominator: 101,766 encounters). User: data team. Question: which variables are missing most, and what kind of missing is it? Decision: drop weight; add a "Missing" level for payer_code and medical_specialty; keep "Not measured" as its own group.*

One patient can be admitted several times: 16,773 patients have 2 or more encounters, and these encounters are **46.2%** of all encounters (Figure 2). Encounters of the same patient tend to be alike, so treating them as independent would make confidence intervals too narrow.

![Figure 2](../viz/figures/fig02_encounters_per_patient.png)

*Figure 2. Encounters per patient (denominator: 71,518 patients). User: statistics team. Question: are encounters repeated within patients? Decision: use cluster-robust standard errors by `patient_nbr` for the 95% CIs of the ORs.*

### 3.2. Integration

The raw data are joined with three reference sources:

- **`IDS_mapping.csv`** decodes `admission_type_id`, `admission_source_id` and `discharge_disposition_id` into readable labels. These are then grouped into broad categories; for discharge: Home / Home with health service / Care facility / Other hospital-rehab / Other-unknown. All three joins match **100%** of rows.
- **ICD-9 disease groups** (`pipeline/lookups/icd9_groups.csv`) use the code ranges of Strack (2014):
    - circulatory 390–459, 785; respiratory 460–519, 786; digestive 520–579, 787;
    - diabetes 250.xx; injury 800–999; musculoskeletal 710–739;
    - genitourinary 580–629, 788; neoplasms 140–239;
    - all other codes, including V/E codes, go to "Other".

    The share of codes that fall into a specific group is 82.1% (`diag_1`), 73.8% (`diag_2`) and 70.9% (`diag_3`).
- **Drug classes** (`pipeline/lookups/drug_classes.csv`) assign the 23 medication columns to classes (biguanide, sulfonylurea, insulin, ...). All 23 columns match.

One distinction matters: **"code matched" is not the same as "true value known"**. Every admission code matches the lookup table, but only 89.8% (admission type), 93.1% (admission source) and 95.3% (discharge disposition) have a real description (Table 3).

### 3.3. Cleaning

Each cleaning rule is a separate function, and it writes the row counts before and after to `docs/quality/cleaning_log.csv`. Cleaning **does not impute missing values**; that is left to the analysis step.

**Table 2. Cleaning steps**

| Rule | Action | Before | Removed | After |
|---|---|---:|---:|---:|
| R1 | Remove encounters with gender "Unknown/Invalid" | 101,766 | 3 | 101,763 |
| R2 | Remove encounters discharged as expired or to hospice (codes 11, 13, 14, 19, 20, 21); these patients cannot be readmitted | 101,763 | 2,423 | 99,340 |
| R3 | Drop column `weight` (96.9% missing) | 99,340 | 0 | 99,340 |
| R4 | Drop constant columns (`examide`, `citoglipton`, `class_unclassified`) | 99,340 | 0 | 99,340 |
| R5 | Relabel "None" as "Not measured" (HbA1c, glucose) | 99,340 | 0 | 99,340 |
| R6 | Create the outcome `readmit_30` = 1 if `readmitted` = "<30" | 99,340 | 0 | 99,340 |

![Figure 3](../viz/figures/fig03_sample_flow.png)

*Figure 3. Sample selection. The 2,423 encounters removed by R2 were: 1,642 expired (code 11), 399 hospice at home (13), 372 hospice in a medical facility (14), and 8 + 2 expired under Medicaid (19, 20); code 21 had no encounters. User: lecturer, readers of the report. Question: how was the analysis sample built? Decision: judge whether the exclusion criteria are reasonable.*

After cleaning, the sample has **99,340 encounters of 69,987 patients**. The early readmission rate is **11.39%** (11,314 encounters).

### 3.4. Quality assurance

Step 4 measures quality on **four dimensions**, on the data before and after cleaning. It also checks the cleaned data against **pandera** rules. If any rule fails, the pipeline stops, so faulty data cannot reach the analysis.

**Table 3. Quality checks after cleaning (99,340 encounters)**

| Dimension | Check | Result |
|---|---|---|
| Uniqueness | `encounter_id` unique; no fully duplicated rows | Pass (100%) |
| Validity | Gender ∈ {Female, Male}; valid age band; length of stay 1–14 days; HbA1c, glucose and drug columns within allowed values | 100% |
| Validity | Patient alive and not in hospice (can be readmitted) | 97.62% → **100%** |
| Outcome | `readmit_30` is 0/1 and agrees with `readmitted` = "<30" | 100% (11,314 encounters = 1) |
| Consistency | `diabetesMed` = No only if no drug given; `change` = Ch only if a drug changed | 100% |
| Consistency | Same gender / race on every encounter of a patient | 99.99% / 99.6% |
| Completeness | All cells (analysis columns) filled | 96.70% → 98.31% |
| Remaining missing | `medical_specialty` 48.94%; `payer_code` 39.66%; `race` 2.25% | "Missing" level in the curated table |
| Remaining missing | `diag_1` 0.02% (→ "Other"); `diag_2` 0.36%, `diag_3` 1.43% (left empty) | No effect on the main question |
| Code lookup | Admission type / source / discharge: code matched 100%; true value known 89.8% / 93.1% / 95.3% | "Unknown" codes grouped as "Other / unknown" |

**Quality conclusion:** the three variables of the main question (`number_inpatient`, `readmitted`, `age`) are 100% complete and 100% valid. The variables with much missing data (specialty, payer) are not in the main model. The data are fit to answer the question.

### 3.5. Storage: a star-schema warehouse (DuckDB)

The Health Facts source is itself a warehouse of 41 tables. The team received only a flat export (one row per encounter) and **rebuilt a smaller star schema** in DuckDB. This is the OLTP → OLAP step from the lectures.

- **Grain of the fact table `fact_encounter`: 1 row = 1 hospital encounter** (99,340 rows). It holds foreign keys, measures (`readmit_30`, `number_inpatient`, length of stay, number of tests, ...) and encounter attributes.
- **Dimensions:** `dim_patient` (age, gender, race), `dim_admission` (admission type and source), `dim_discharge` (discharge disposition), `dim_diagnosis` (ICD-9 code → disease group), `dim_specialty`, `dim_medication` (drug → drug class).
- **Bridge tables:** `bridge_encounter_diagnosis` (3 diagnoses per encounter) and `bridge_encounter_medication` (drugs given in each encounter). The bridges model many-to-many relations without duplicating fact rows.
- DuckDB enforces primary and foreign keys. The dashboard opens the warehouse **read-only**.

![Figure 5](../viz/figures/fig05_star_schema.png)

*Figure 5. Simplified star schema and the grain of `fact_encounter`. User: lecturer, data team. Question: how are the data organised for OLAP queries? Decision: know which tables take part in each query.*

### 3.6. Analysis-ready data and reproducibility

Step 6 creates `data/curated/encounters.parquet` (99,340 rows) with the analysis variables. Categorical variables are stored with the **reference level first**, so regression formulas use the right comparison group. Every column is described in `docs/data_dictionary.md`.

The results can be reproduced:
- the raw files are checked with SHA-256;
- the environment is fixed with Docker (`python:3.11-slim`, `requirements.txt`);
- all intermediate data and the DuckDB warehouse are stored in git.

The command `docker compose run --rm pipeline && docker compose up -d dashboard` rebuilds everything from `data/raw/`.

## 4. OLAP: readmission rate by discharge destination

This section shows how the warehouse answers the operational questions of the **quality manager**. The rates here are **descriptive and unadjusted**: differences between groups may reflect different patients.

### 4.1. Roll-up: by discharge group

Rolling up the 99,340 encounters to 5 discharge groups (Figure 6), **discharges to another hospital / rehab facility** have the highest early readmission rate: **20.9%** (1,231/5,887 encounters), almost twice the overall 11.4%. Next come:
- care facility (SNF/ICF/nursing): 14.7%;
- home with health service: 12.7%;
- other / unknown: 12.1%;
- home: 9.3%, the lowest rate in the largest group (60,232 encounters).

![Figure 6](../viz/figures/fig06_olap_rollup.png)

*Figure 6. Roll-up: 30-day readmission rate by discharge group, with 95% Wilson CIs. User: quality manager. Question: which discharge group has the highest rate? Decision: select transfers / rehab discharges for a review of care-transition plans.*

### 4.2. Drill-down: opening "Other hospital / rehab"

The group with the highest rate is opened into its detailed discharge destinations (Figure 7). The detailed levels add up to 5,887 encounters, **exactly matching the parent group**.

- The two destinations with the **most encounters** are:
    - transfer to a rehab facility (code 22): 1,992 encounters, **27.7%**;
    - transfer to another short-term hospital (code 2): 2,128 encounters, 16.1%.

    Reviewing hand-over procedures here would have the most effect.
- Transfer to a psychiatric hospital or unit (code 28) has a high rate (36.7%) but only 139 encounters. Very small groups (codes 9, 10, 27: 5–21 encounters) have very wide CIs and should not be used for conclusions.
- Transfer to a long-term care hospital (code 23) has a low rate: 7.3% (412 encounters).

![Figure 7](../viz/figures/fig07_olap_drilldown.png)

*Figure 7. Drill-down: "Other hospital / rehab" by detailed discharge destination (denominator: 5,887 encounters). User: quality manager, discharge team. Question: within the high-rate group, which destinations contribute most? Decision: select transfers to rehab facilities and short-term hospitals for a review of hand-over procedures.*

Technical note: the original example drill-down query (`pipeline/sql/olap_examples.sql`) takes the 8 largest discharge destinations over **all** data, without filtering on the parent group, so it contains only 3 of the 8 destinations of this group. Figure 7 uses a query filtered on the parent group. Slice, dice and the pivot through the bridge table are in Appendix A.

## 5. Methods

- **Sample:** all 99,340 cleaned encounters (69,987 patients).
- **Exposure:** inpatient admissions in the previous 12 months, in 4 groups 0 / 1 / 2 / ≥3. Group 0 is the reference.
- **Outcome:** readmission within 30 days (`readmit_30`).
- **Descriptive statistics:** for each group, early readmissions / total encounters and the rate (%). The 95% CI of a rate uses the Wilson method (in the figures).
- **Logistic regression** (statsmodels):
    - crude OR from `readmit_30 ~ C(prior_adm)`;
    - adjusted OR from `readmit_30 ~ C(prior_adm) + C(age)`, with age in 10-year bands.
- **Correlated data:** the 95% CIs of the ORs use **cluster-robust standard errors by patient** (`patient_nbr`, 69,987 clusters), because 46.2% of encounters belong to patients with several encounters (Figure 2).
- **Sample size:** with 99,340 encounters and 11,314 events, even the smallest group (≥3) has 6,814 encounters and 1,799 events. This is enough to estimate the ORs with narrow CIs (width < 0.6 OR units).
- **Reporting:** effects (ORs) with 95% CIs, not only p-values. An OR compares **odds**, not risks.

## 6. Results

### 6.1. Main results table

**Table 4. Prior-year hospital admissions and readmission within 30 days**

| Prior-year hospital admissions | Early readmissions / total encounters | Rate (%) | Crude OR (95% CI) | Age-adjusted OR (95% CI) |
|---|---:|---:|---:|---:|
| 0 | 5,690 / 66,242 | 8.59 | 1.00 (reference) | 1.00 (reference) |
| 1 | 2,516 / 18,984 | 13.25 | 1.63 (1.55–1.71) | 1.61 (1.53–1.69) |
| 2 | 1,309 / 7,300 | 17.93 | 2.33 (2.18–2.48) | 2.30 (2.16–2.46) |
| ≥3 | 1,799 / 6,814 | 26.40 | 3.82 (3.55–4.11) | 3.83 (3.56–4.12) |
| Total | 11,314 / 99,340 | 11.39 | | |

*Unit of analysis: hospital encounter (n = 99,340; 69,987 patients). Logistic regression (statsmodels); adjusted OR adjusted for age (10-year bands). 95% CI from cluster-robust standard errors by patient. Source: `results/main_table.csv` (`analysis/main_table.py`). Users: quality manager, discharge team, diabetes care lead. Question: how does the early readmission rate differ by prior-year admissions, after adjusting for age? Decision: use prior-year admissions as a screening flag in discharge planning.*

### 6.2. Risk and burden: two different views

![Figure 8](../viz/figures/fig08_rate_and_events.png)

*Figure 8. Rate and number of early readmissions by prior-year admissions. User: quality manager, discharge team. Question: which group has the highest risk, and which contributes the most readmissions? Decision: prioritise follow-up after discharge for patients with ≥3 prior admissions, without ignoring the 0 group, which has the most readmissions.*

- **Risk rises step by step.** The early readmission rate climbs steadily from 8.59% (0) to 13.25%, 17.93% and **26.40%** (≥3). About **1 in 4** patients with ≥3 prior-year admissions is back within 30 days, about 3 times the rate of the 0 group.
- **The burden is in the large group.** The ≥3 group is only 6.9% of encounters but 15.9% of early readmissions (1,799/11,314). Groups with ≥1 admission are 33.3% of encounters and 49.7% of readmissions. The 0 group still has **50.3%** of readmissions (5,690), simply because it is the largest group.

### 6.3. Strength of the association after adjusting for age

![Figure 9](../viz/figures/fig09_forest_plot.png)

*Figure 9. Forest plot of crude (grey circles) and age-adjusted (blue squares) ORs, log scale (denominator: 99,340 encounters, 69,987 patient clusters). User: diabetes care lead, quality manager. Question: how strong is the association after adjusting for age? Decision: include prior-year admissions in the risk-screening criteria at discharge.*

- Compared with the 0 group, the age-adjusted odds of early readmission are **1.61** times higher with 1 prior admission, **2.30** with 2 and **3.83** with ≥3. There is a clear **dose–response** relation.
- Every 95% CI lies entirely above 1, and the CIs of neighbouring groups do not overlap, so the steps are stable.
- Crude and adjusted ORs are almost equal (e.g. ≥3: 3.82 vs 3.83), so **age does not confound** this association.

## 7. Interactive dashboard

The Streamlit dashboard (`dashboard/app.py`) reads the DuckDB warehouse read-only and the results file `results/main_table.csv`.
- Run it with `streamlit run dashboard/app.py` or `docker compose up -d dashboard` (http://localhost:8501).
- Online: https://hust-diabetes.streamlit.app.

Each tab opens with a box stating **user · question · decision supported**.

| Tab | User | Question | Decision | Content |
|---|---|---|---|---|
| **Main result** | Diabetes care lead; discharge team | How much higher is early readmission with 1 / 2 / ≥3 prior admissions, before and after adjusting for age? | Whether to use prior-year admissions as a flag for follow-up after discharge | Headline figures, rates with 95% CIs, forest plot, main results table |
| **Explore by group** | Quality manager | Does the risk gradient hold in a chosen group of patients; where are readmissions concentrated? | Which unit, admission route or discharge pathway to review first | 6 filters (slice / dice), roll-up and drill-down on 6 dimensions with a sum check, small groups hidden |
| **Data quality** | Quality manager; readers of the results | How many encounters were removed and why; how complete are the data? | Whether the data are reliable enough for this question | Cleaning steps, missing values before/after, quality checks |

The dashboard refits no model. The *Main result* tab shows exactly the output of `analysis/main_table.py`; the *Explore by group* tab shows descriptive, unadjusted rates.

## 8. Discussion

### 8.1. Interpretation

Prior-year admissions are strongly associated with early readmission, in a dose–response pattern, and age does not explain the association. The number of prior admissions may stand for things that make patients likely to return:
- disease severity;
- comorbidity burden;
- ability to self-manage;
- support at home.

In practice, what matters is that this variable is **available at discharge and easy to use**: no complex score, just a count from the record.

### 8.2. Implications for each user

- **Discharge team / clinicians:** patients with ≥2 prior-year admissions (early readmission 18–26%) should get priority for a phone call, an early follow-up visit or a transition nurse.
- **Quality manager:** the flag "≥1 prior-year admission" covers 49.7% of early readmissions while targeting 33.3% of encounters. It must be combined with other criteria, since the 0 group still has half of the readmissions. Transfers to rehab facilities (27.7%) are the place to review hand-over procedures.
- **Diabetes care lead:** the evidence is strong and stable enough to add prior-year admissions to the risk-screening criteria. Whether an intervention works has to be tested separately in an interventional study.

### 8.3. Limitations

1. **Observational design:** the results are associations and do not prove causation. Reducing prior-year admissions would not necessarily reduce readmissions.
2. **Adjusted for age only**, as the question specifies. Other factors (primary diagnosis, comorbidities, discharge destination, ...) are not in the model, so residual confounding is possible.
3. **An OR is not a risk ratio:** when the outcome is not rare (26.4% in the ≥3 group), the OR is larger than the risk ratio. The crude rate ratio of ≥3 vs 0 is about 3.1, against an OR of 3.8.
4. **The outcome covers only readmissions recorded in the Health Facts system.** Readmissions elsewhere may be missed.
5. **No hospital identifier or location**, so hospital differences cannot be studied and no map is possible. The data are from 1999–2008, and clinical practice may have changed.
6. **The order of a patient's encounters** has no dates. The main question, however, uses `number_inpatient`, which is recorded in each encounter, so it does not depend on this order.

### 8.4. Comparison with Strack et al. (2014)

The team used the same dataset and the same conventions as the Strack paper:
- expired / hospice encounters removed;
- ICD-9 grouped with the same code ranges;
- "None" in HbA1c treated as "not measured", not as missing.

The main differences:
- Strack kept only the **first encounter of each patient**, while this report uses **all encounters** and handles correlation with cluster-robust standard errors;
- Strack focused on HbA1c measurement, while the exposure here is prior-year admissions.

## 9. Conclusion

1. From 101,766 raw encounters, a reproducible data management process (collection, integration, cleaning, quality assurance, star-schema storage) produced an analysis sample of **99,340 encounters / 69,987 patients**. The variables of the main question are 100% complete and valid.
2. The early readmission rate rises from **8.59%** (no prior admission) to **26.40%** (≥3 prior-year admissions). After adjusting for age, the ORs are **1.61 / 2.30 / 3.83** for 1 / 2 / ≥3 admissions (≥3: 95% CI 3.56–4.12).
3. Prior-year admissions are a **simple screening flag, available at discharge**, for prioritising follow-up after discharge. The flag should be combined with other criteria, since patients with no prior admission still account for half of early readmissions.

## 10. Reproducing the results

| Task | Command |
|---|---|
| Run everything (pipeline, analysis, figures) | `python run_all.py` |
| Rebuild figures and tables only | `python run_all.py viz` |
| Build this report as PDF | `python report/build_pdf.py en` |
| Docker: pipeline, then dashboard | `docker compose run --rm pipeline && docker compose up -d dashboard` |

Code: https://github.com/cuongbui312/diabetes. The index of all figures, tables and number checks (30 checks, all passing) is `viz/README.md`.

## Appendix A. Other OLAP queries

The figures in this appendix are **descriptive and unadjusted**. They show slice, dice and a pivot through a bridge table on the warehouse.

### A.1. Slice: HbA1c testing in patients with a primary circulatory diagnosis

The warehouse is sliced on one value of the diagnosis dimension (circulatory group, 29,680 encounters). The early readmission rate is almost the same with and without HbA1c measurement:
- measured: 11.1% (581/5,230);
- not measured: 11.8% (2,888/24,450).

The 95% CIs of the two groups overlap. Only 17.6% of encounters in this group had HbA1c measured.

![Figure A1](../viz/figures/figA1_olap_slice.png)

*Figure A1. Slice: readmission by HbA1c measurement, primary circulatory diagnosis. User: diabetes care lead. Question: within circulatory diagnoses, does the rate differ by HbA1c testing? Decision: select circulatory encounters without an HbA1c test for a review of testing practice.*

### A.2. Dice: age group × admission source (emergency admissions only)

The warehouse is filtered on several dimensions at once (52,369 emergency encounters). There are no empty cells: every combination has at least 20 encounters. Cells with enough encounters range from 10% to 13%, highest in the 80+ group (12.9% via the emergency room, 13.2% via referral). The higher cells (<40, transfer 14.8%, n = 169; <40, other 15.0%, n = 20) are small and have wide CIs.

![Figure A2](../viz/figures/figA2_olap_dice.png)

*Figure A2. Dice: age group × admission source, emergency admissions only. User: quality manager, emergency department. Question: which age × admission-source combination has a high rate? Decision: select high-rate cells with enough encounters for review.*

### A.3. Pivot through the bridge table: diabetes drug classes

The query goes through `bridge_encounter_medication` → `dim_medication`, and each (encounter, drug class) pair is counted once. One encounter can be in several classes, so the total n (117,516) is larger than the number of encounters given a diabetes drug (76,717).
- Highest rates: meglitinide (12.8%) and insulin (12.4%; 52,964 encounters).
- Lowest rates: biguanide/metformin (9.8%) and alpha-glucosidase inhibitor (9.4%).

These differences reflect how sick the patients on each drug are, **not the effect of the drugs**.

![Figure A3](../viz/figures/figA3_olap_drug_class.png)

*Figure A3. 30-day readmission by diabetes drug class (via the bridge table). User: diabetes care lead, clinical pharmacist. Question: which drug classes go with higher readmission? Decision: select insulin-treated encounters for a review of discharge medication instructions.*

## Appendix B. Missing values before and after cleaning

![Figure 4](../viz/figures/fig04_missing_before_after.png)

*Figure 4. Missing values before (101,766 encounters) and after cleaning (99,340 encounters). The weight column is dropped; the other variables barely change because cleaning does not impute. User: data team, statistics team. Question: how far did cleaning resolve missing values? Decision: which variables need a "Missing" level or a sensitivity analysis.*

## Appendix C. Team

| Pair | Role | Hand-over |
|---|---|---|
| Pair A: Data engineering | Profiling, integration, cleaning, quality, star schema, feature preparation | `data/curated/encounters.parquet`, `data/warehouse.duckdb`, `docs/data_dictionary.md`, quality report |
| Pair B: Statistics | Main results table (crude and age-adjusted ORs) | `results/main_table.csv`, `results/main_table.md` |
| Pair C: Visualization & communication | Figures, tables, dashboard, report | `viz/`, `dashboard/app.py`, `report/` |

Cross-review: A reviews B, B reviews C, C reviews A.
