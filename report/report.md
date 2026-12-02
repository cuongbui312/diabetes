# Readmission of diabetic inpatients: who is at risk, and does in-hospital diabetes care help?

**Data Storage and Management: final project, Topic 1 (statistics in medicine)**
Dataset: Diabetes 130-US Hospitals 1999–2008 (UCI #296, doi:10.24432/C5230J).
Benchmark: Strack et al. (2014), *Impact of HbA1c Measurement on Hospital Readmission Rates*, BioMed Research International (PMC3996476).

All numbers in this report are computed by the scripts in this repository (`python run_all.py`).
The sources are `results/*.csv` and `docs/quality/*`.

---

## 1. Problem, users and data

### 1.1 Problem statement
> Which diabetic inpatients are at high risk of 30-day readmission, and is in-hospital diabetes
> management (HbA1c testing, medication changes) associated with lower readmission?

### 1.2 Users and their needs (personas)

| Persona | Question they ask | Decision they make | Our output |
|---|---|---|---|
| **Hospital quality manager** | Where are 30-day readmissions concentrated? | Where to assign care-transition nurses | Dashboard (visual 5), Fig. 7 |
| **Discharge team / clinician** | Which patient in front of me is high-risk? Does changing diabetes medication help? | Whom to flag before discharge; medication review | Risk model + cut-off table (Fig. 6), Fig. 4 |
| **Diabetes care lead** | Is HbA1c testing during admission linked to fewer readmissions, and for whom? | Whether to make HbA1c testing a standard protocol | Fig. 2, regression results |
| *Data team (internal)* | Can we trust the variables? | What to drop, recode or impute | Quality report, Fig. 1 |

### 1.3 Data availability, quality and coverage
- **Source.** The data were extracted from Health Facts (Cerner), a national EHR warehouse
  covering 130 US hospitals between 1999 and 2008. Each row is an inpatient encounter of a
  diabetic patient with a stay of 1–14 days, at least one lab test and medication given.
- **Size.** 101,766 encounters from 71,518 patients. 16,773 patients have more than one
  encounter, with a maximum of 40.
- **Outcome.** 11,357 encounters (11.2%) were readmitted within 30 days.
- **Exposure.** HbA1c was measured in only 16.7% of encounters.
- **Coverage gaps:**
  - `weight` is 96.9% missing.
  - `medical_specialty` is 49.1% missing.
  - `payer_code` is 39.6% missing.
  - `race` is 2.2% missing.
  - **There is no hospital identifier and no hospital location.** We cannot compare hospitals
    or draw a map, and clustering within a hospital cannot be modelled.
  - No dates, only the order of encounters.

Full profile: `docs/quality/profile_summary.md`.

---

![Figure 0. Exploratory overview of the cleaned encounters: age, length of stay, outcome and HbA1c testing.](../viz/figures/fig0_eda_overview.png)

*Figure 0. Exploratory overview of the cleaned encounters: age, length of stay, outcome and HbA1c testing.*

## 2. Data management process (Pair A)

### 2.1 Collection and storage: data lake zones
| Zone | Content | Format |
|---|---|---|
| `data/raw/` | `diabetic_data.csv`, `IDS_mapping.csv`, never modified | CSV |
| `data/cleaned/` | typed, decoded, rule-cleaned encounters | Parquet |
| `data/curated/` | analysis-ready table with engineered features | Parquet |
| `data/warehouse.duckdb` | star schema for OLAP and the dashboard | DuckDB |

The raw zone is schema-on-read: files are kept exactly as received and types are applied
when they are read. At 18 MB the data fit on one laptop, so a distributed file system
(HDFS) is not needed. A columnar format (Parquet) and an embedded OLAP engine (DuckDB) are
enough. The `data/` folder is never committed to git and is shared through Google Drive.

### 2.2 Integration
| Join | Matched | Note |
|---|---:|---|
| IDS_mapping → admission_type_id | 101,766 / 101,766 | codes such as NULL, Not Mapped and Not Available are decoded as *Unknown* |
| IDS_mapping → discharge_disposition_id | 101,766 / 101,766 | |
| IDS_mapping → admission_source_id | 101,766 / 101,766 | |
| ICD-9 ranges (Strack Table 2) → diag_1 | 83,573 / 101,745 in a named group | the rest, including V and E codes, is grouped as *Other* |
| Drug-class lookup → 23 medication columns | 23 / 23 | Biguanide, Sulfonylurea, Meglitinide, TZD, α-glucosidase inhibitor, Insulin, Combination |

The lookup tables are in `pipeline/lookups/`. `IDS_mapping.csv` stacks three tables in one
file, so `read_ids_mapping()` in `pipeline/common.py` splits it before joining.

### 2.3 Cleaning (rules from the team agreement)
| Rule | Rows removed | Rows left |
|---|---:|---:|
| R1 gender = Unknown/Invalid | 3 | 101,763 |
| R2 expired or hospice discharge (ids 11, 13, 14, 19, 20, 21): cannot be readmitted | 2,423 | **99,340** |
| R3 drop `weight` (96.9% missing) | – | |
| R4 drop constant columns `examide` and `citoglipton` | – | |
| R5 A1Cresult / max_glu_serum `None` → *Not measured*, kept as a category because it is the exposure | – | |
| R6 outcome `readmit_30 = (readmitted == "<30")` | – | 11.39% readmitted |

### 2.4 Quality assurance
- **Quality report.** `docs/quality/quality_report.md` measures completeness, validity,
  consistency and uniqueness before and after cleaning (Fig. 1).
- **Uniqueness.** `encounter_id` is unique and there are no duplicated rows.
- **Validity.** Every validity check is 100% after cleaning. The check "patient alive, not in
  hospice" rises from 97.6% to 100%.
- **Consistency.** 99.6% of encounters belong to a patient whose race is recorded the same way
  at every visit. This is a property of the source, so it is documented rather than changed.
- **Automated rules.** A pandera schema (`pipeline/04_quality.py`) checks the cleaned table and
  stops the pipeline if a rule fails. Rules include no deceased or hospice patients, valid
  categories, length of stay within 1–14 days, and `readmit_30` matching `readmitted`.

![Figure 1. Missing values and data quality before and after cleaning. User: data team · Question: which variables can we trust? · Decision: drop weight; Missing category + MICE check.](../viz/figures/fig1_missingness_quality.png)

*Figure 1. Missing values and data quality before and after cleaning. User: data team · Question: which variables can we trust? · Decision: drop weight; Missing category + MICE check.*

### 2.5 Storage (OLAP): star schema
- **Tables.** One fact table (`fact_encounter`, 99,340 rows), six dimensions (patient,
  admission, discharge, diagnosis, specialty, medication) and two bridge tables (3 diagnoses
  per encounter; drugs given). Diagram: `docs/star_schema.md`.
- **Keys.** DuckDB enforces the primary and foreign keys.
- **Check.** The readmission rate in the warehouse equals the rate in the cleaned Parquet file.
- **Example queries.** Roll-up, drill-down, slice, dice and a pivot through a bridge table are
  in `docs/olap_examples.md`. Example: readmission rises from 9.3% when discharged home to
  20.9% when transferred to another hospital or rehab.

### 2.6 Feature engineering
- **Outcome and exposure.** Binary outcome; `hba1c_tested`; the 4-level HbA1c group as in
  Strack (not measured / below 8% / above 8% without medication change / above 8% with
  medication change).
- **Groupings.**
  - age in 4 groups
  - admission source in 4 groups
  - discharge destination in 5 groups
  - specialty in 7 groups, including *Missing*
  - primary diagnosis in 9 groups
- **History and drugs.** Prior visits, visit index per patient, and number of drugs and dose
  changes.
- **Dictionary.** `docs/data_dictionary.md`.
- **Main analysis sample.** The first encounter of each patient: **69,987 patients**, with a
  readmission rate of 8.98%. Strack et al. report 69,984 after the same exclusions, so our
  pipeline reproduces their sample almost exactly.

---

## 3. Statistical analysis (Pair B)

### 3.1 Study design and biases
- **Design.** Retrospective, observational analysis of an EHR extract with defined inclusion
  criteria. Associations only: this is not a trial.
- **Selection bias.** Only diabetic encounters that meet the inclusion criteria are present.
  Readmissions to a hospital outside the network are not seen.
- **Confounding by indication.** Sicker patients are tested and treated more, so crude
  comparisons are biased. We adjust with regression and with propensity scores.
- **No hospital identifier.** Differences between hospitals cannot be adjusted for.
- **Missing data that is not MCAR** (see 3.5).

### 3.2 Sample size and power (`analysis/01_sample_size.py`)
- **Required size.** Detecting a drop from 11% to 9% (α = 0.05 two-sided, power 80%) needs
  **3,524 patients per group**.
- **Main comparisons.** We have 12,846 tested and 57,141 untested patients, with power above
  0.99. The smallest detectable difference is 9.1% vs 8.3%.
- **Underpowered subgroups.** Some subgroups are below 80% power for the 11% vs 9%
  comparison:
  - Race: Hispanic (power 0.21), Asian (0.09), Other (0.15) and Missing (0.21).
  - Age: under 40 (0.54).
  - Primary diagnosis: Injury (0.32), Musculoskeletal (0.25), Genitourinary (0.29),
    Neoplasms (0.17) and Digestive (0.44).

  A "no difference" result in these groups is not evidence of no effect.

### 3.3 Statistical tests (`analysis/02_descriptive_tests.py`, first encounters)
| Comparison | Groups | Effect size | p |
|---|---|---|---|
| Readmission vs HbA1c tested | 8.40% vs 9.11% | risk difference −0.71 pts (−1.25 to −0.18); OR 0.91 (0.85–0.98); Cramér's V 0.010 | 0.011 |
| Readmission vs medication changed | 9.44% vs 8.60% | risk difference +0.84 pts (0.41 to 1.26); OR 1.11 (1.05–1.17); V 0.014 | 0.0001 |
| Length of stay by readmission (Mann–Whitney) | median 4 vs 3 days | rank-biserial r = 0.12 | <0.001 |
| Lab tests by readmission (Mann–Whitney) | median 46 vs 44 | r = 0.07 | <0.001 |

The p-values are small because n is large, but **the effect sizes are very small**: Cramér's V
is about 0.01. This is why we report effect sizes alongside every p-value. Table 1 is in
`results/table1.csv`.

### 3.4 Regression (`analysis/03_regression.py`)
**Model.** Logistic regression of readmission on HbA1c tested × primary diagnosis, adjusted
for the following, in the first-encounter sample (n = 69,987):
- age, gender and race
- admission type and source
- discharge destination
- specialty
- length of stay, lab tests, procedures, medications and number of diagnoses
- prior outpatient, emergency and inpatient visits

**Results.**

- **Interaction.** The interaction improves the model (likelihood-ratio test χ² = 20.0,
  df = 8, p = 0.011). As Strack et al. found, the association between HbA1c testing and
  readmission **depends on the primary diagnosis**.
- **Adjusted OR of testing within each diagnosis group:**
  - Respiratory: **0.74 (0.59–0.92)**
  - Diabetes: **0.80 (0.65–0.98)**
  - Injury: **0.60 (0.43–0.83)**
  - Circulatory, the largest group: 1.02 (0.91–1.14), no association
  - All other groups: confidence intervals include 1
- **4-level HbA1c group, without interaction** (reference: not measured). All three estimates
  are below 1 but none is significant:
  - below 8%: 0.92 (0.84–1.01)
  - above 8% without medication change: 0.87 (0.74–1.03)
  - above 8% with medication change: 0.96 (0.85–1.08)
- **Strongest adjusted risk factors:**
  - each prior inpatient admission: OR **1.41 (1.36–1.45)**
  - each prior emergency visit: 1.08 (1.04–1.13)
  - discharge to another hospital or rehab: **2.93 (2.68–3.21)**
  - discharge to a care facility: **1.80 (1.66–1.95)**
  - discharge home with health service: 1.22 (1.12–1.33)
  - each extra diagnosis: 1.03 (1.01–1.04)
  - each extra day in hospital: 1.02 (1.01–1.03)
  - Patients aged 40–59 have lower odds than those aged 60–79: 0.81 (0.76–0.87).
- **Count model for prior inpatient admissions.** A Poisson model was over-dispersed (Pearson
  dispersion 2.00), so a negative binomial model was used (AIC 65,207 vs 73,822 for Poisson).
  Patients tested for HbA1c had 36% fewer prior admissions (IRR 0.64, 0.60–0.69). Each extra
  diagnosis is linked to 14% more prior admissions (IRR 1.14).

![Figure 2. 30-day readmission by primary diagnosis, HbA1c tested vs not (95% CI), with the adjusted OR of testing. User: diabetes care lead · Question: is testing linked to lower readmission, for which diagnoses? · Decision: where to start routine HbA1c testing.](../viz/figures/fig2_readmission_diag_hba1c.png)

*Figure 2. 30-day readmission by primary diagnosis, HbA1c tested vs not (95% CI), with the adjusted OR of testing. User: diabetes care lead · Question: is testing linked to lower readmission, for which diagnoses? · Decision: where to start routine HbA1c testing.*

### 3.5 Missing data (`analysis/04_missing_data.py`)
- **Mechanism.**
  - Missing payer, specialty and race are each associated with observed variables. For example,
    readmission is 9.9% when payer is missing and 8.3% when it is recorded (p < 0.001).
  - Missingness also depends on admission source and discharge destination (all p < 0.001).
  - The data are therefore **not MCAR**. MAR is plausible because missingness depends on
    hospital and admission pathway. MNAR cannot be ruled out from the data alone.
- **Three approaches, same model:**

| Term | Complete case (n = 17,725, 25%) | *Missing* category (n = 69,987) | MICE, m = 5, Rubin's rules |
|---|---|---|---|
| HbA1c tested | 0.95 (0.81–1.12) | 0.93 (0.87–1.01) | 0.92 (0.86–0.99) |
| Prior inpatient admission (+1) | 1.49 (1.38–1.61) | 1.39 (1.35–1.44) | 1.41 (1.36–1.45) |
| Discharged to care facility | 1.60 (1.36–1.89) | 1.82 (1.67–1.97) | 1.77 (1.63–1.92) |

Complete-case analysis throws away 75% of patients, so its intervals are much wider and its
estimates move. The *Missing* category and MICE agree closely, which supports using the
simpler *Missing* category in the main models.

### 3.6 Correlated data (`analysis/05_correlated_data.py`)
- **Clustering.** 46% of encounters come from patients with two or more encounters. The
  within-patient correlation of the outcome is ρ = 0.041.
- **Models compared:**
  - (a) naive logistic regression on all encounters
  - (b) first encounter only
  - (c) GEE with independence working correlation
  - (d) GEE with exchangeable working correlation, clustered on patient
- **Two-step GEE.** statsmodels' iterative estimate of the exchangeable correlation diverged
  on this data, because a few patients with up to 40 encounters dominate the pairwise
  estimate. We therefore estimate ρ once from the independence-model residuals and then hold
  it fixed. The sandwich standard errors remain valid.
- **Standard errors.** Robust SEs are 3% larger than naive SEs (median) and 6% larger for
  prior inpatient admissions. Ignoring clustering overstates precision.
- **Odds ratios differ more than SEs.** Prior inpatient admissions have OR 1.31 in the naive
  model, 1.26 with GEE and 1.41 on first encounters. Frequent attenders dominate the
  all-encounter data, so the first-encounter subset (one row per patient, independent) is our
  main analysis, and GEE is the sensitivity analysis.
- **Mixed model.** A model with a random intercept per patient (plan item d) needs more memory
  than a laptop has in statsmodels for 70,000 random effects. R `lme4::glmer` would be the
  tool for it.

![Figure 3. Odds ratios of key risk factors under four methods (naive, first encounter, GEE, MICE). User: clinical team · Question: which risk factors are robust? · Decision: discharge checklist.](../viz/figures/fig3_forest_plot.png)

*Figure 3. Odds ratios of key risk factors under four methods (naive, first encounter, GEE, MICE). User: clinical team · Question: which risk factors are robust? · Decision: discharge checklist.*

### 3.7 Efficiency of treatment: medication change (`analysis/06_treatment_effect.py`)
- **Question.** Among first-encounter patients receiving diabetes medication (n = 53,302;
  59.1% had a change), is changing the medication associated with readmission?
- **Propensity score.** Built from 17 pre-treatment confounders. Discharge destination is
  excluded because it is decided after the treatment.
- **Weighting and balance.** We used stabilised IPTW weights: mean 1.00, maximum 23.8. Before
  weighting, 9 covariate levels had |SMD| > 0.1, the largest being number of medications at
  0.42. After weighting none did (maximum 0.05; Love plot in Fig. 4).
- **Results:**

| Estimate | OR (95% CI) | p |
|---|---|---|
| Crude | 1.00 (0.95–1.07) | 0.88 |
| Regression-adjusted | 0.98 (0.92–1.04) | 0.48 |
| **IPTW** | **0.97 (0.91–1.04)** | 0.38 |

- **Adjusted readmission rate.** 9.4% with a medication change and 9.6% without.
- **Interpretation.** In all first encounters the crude test suggested more readmission after
  a change (9.44% vs 8.60%). That difference disappears once we compare like with like:
  patients on diabetes medication, with confounders balanced.
- **Conclusion.** There is **no evidence that changing diabetes medication during the stay, by
  itself, is associated with fewer or more readmissions**. This is an association adjusted
  for measured confounders, not a causal effect.

![Figure 4. Covariate balance before and after IPTW (Love plot) and crude vs adjusted readmission rates. User: clinician · Question: does a medication change help? · Decision: medication review at discharge.](../viz/figures/fig4_love_plot_treatment.png)

*Figure 4. Covariate balance before and after IPTW (Love plot) and crude vs adjusted readmission rates. User: clinician · Question: does a medication change help? · Decision: medication review at discharge.*

### 3.8 Risk model (`analysis/07_risk_model.py`)
- **Method.** Logistic regression trained on 70% of patients and tested on the other 30%. The
  split is by patient, so no patient appears in both sets.
- **Discrimination.** AUC **0.66 (0.65–0.67)**, which is moderate and typical for this dataset.
- **Calibration.** Very good: slope 1.01 (0.95–1.08), intercept 0.04. The mean predicted risk
  is 11.3% and the observed rate is 11.4%.
- **Cut-offs.** Flagging the **top 20%** (predicted risk ≥ 14%) catches 36% of readmissions, and
  1 in 4.8 flagged patients is readmitted. Flagging the top 10% catches 22%, with 1 in 4.0
  readmitted (`results/risk_cutoffs.csv`).

---

![Figure 6. Calibration of the risk model by decile and the sensitivity / PPV trade-off of flagging cut-offs. User: discharge team · Question: whom to flag? · Decision: choose the cut-off by nurse capacity.](../viz/figures/fig6_risk_calibration.png)

*Figure 6. Calibration of the risk model by decile and the sensitivity / PPV trade-off of flagging cut-offs. User: discharge team · Question: whom to flag? · Decision: choose the cut-off by nurse capacity.*

## 4. Visualization and communication (Pair C)

Every figure states its **User · Question · Decision** (`viz/captions.md`).

| # | Figure | User → question → decision |
|---|---|---|
| 0 | `fig0_eda_overview.png` | All → what do key variables look like? → confirms a rare outcome and rare testing |
| 1 | `fig1_missingness_quality.png` | Data team → can we trust these variables? → drop weight; *Missing* category + MICE check |
| 2 | `fig2_readmission_diag_hba1c.png` | Diabetes care lead → is testing linked to lower readmission, for which diagnoses? → routine HbA1c testing, starting where the link is clear |
| 3 | `fig3_forest_plot.png` | Clinical team → which risk factors are robust? → discharge checklist |
| 4 | `fig4_love_plot_treatment.png` | Clinician → does a medication change help after adjustment? → medication review |
| 5a | `dashboard/app.py`, tab *Readmission hotspots* (Fig. 5a) | Quality manager → where are readmissions concentrated? → where to assign transition nurses |
| 5b | `dashboard/app.py`, tab *HbA1c testing* (Fig. 5b) | Diabetes care lead → is testing linked to lower readmission, for whom, and where is testing rare? → where to start routine HbA1c testing |
| 6 | `fig6_risk_calibration.png` | Discharge team → whom to flag? → risk cut-off chosen by nurse capacity |
| 7 | `fig7_story_slide.png` | Management → what is the one takeaway? → approve the protocol |

**Design choices:**
- Rates are drawn on a common axis with 95% Wilson CIs, and ORs with 95% CIs on a log scale.
- Bars and rows are sorted by value.
- Labels are placed directly on the chart where possible.
- Grey is used for context and the Okabe–Ito palette, which is colour-blind safe, for
  emphasis. The palette was checked with a validator.
- **No pie charts.** There are many categories, and rates need a common axis.
- **No map.** The dataset has no hospital location.

**Dashboard.**
- **Filters:** age, admission source, discharge destination, specialty and primary diagnosis.
- **KPIs:** encounters, readmission rate with a 95% CI, % tested for HbA1c, and mean length
  of stay.
- **Chart:** rate by any dimension with CIs. A group is highlighted when its whole CI lies
  above the hospital-wide rate.
- **Excess readmissions table:** readmissions above what the hospital-wide rate predicts,
  which ranks groups by high rate × high volume. This shows where a nurse would prevent the
  most readmissions.
- **HbA1c tab** (diabetes care lead), using the same filters:
  - KPIs: % tested, and readmission for tested vs untested patients with the difference
    and its 95% CI.
  - Readmission for tested vs untested patients by any dimension, with CIs.
  - Testing rate by group, showing where testing is rare.
  - Readmission in Strack's four HbA1c groups.
  - The adjusted ORs of testing per primary diagnosis from the regression model. These are
    labelled as not affected by the filters.

---

![Figure 5a. Dashboard, tab Readmission hotspots. User: quality manager · Question: where are readmissions concentrated? · Decision: where to assign care-transition nurses.](../viz/figures/fig5a_dashboard_hotspots.png)

*Figure 5a. Dashboard, tab Readmission hotspots. User: quality manager · Question: where are readmissions concentrated? · Decision: where to assign care-transition nurses.*

![Figure 5b. Dashboard, tab HbA1c testing. User: diabetes care lead · Question: where is testing rare, and where is it linked to fewer readmissions? · Decision: where to start routine testing.](../viz/figures/fig5b_dashboard_hba1c.png)

*Figure 5b. Dashboard, tab HbA1c testing. User: diabetes care lead · Question: where is testing rare, and where is it linked to fewer readmissions? · Decision: where to start routine testing.*

## 5. Findings and recommendations

1. **Prior admissions and discharge destination are the strongest and most robust risk
   factors.**
   - Readmission rises from 9% for patients with no admission in the previous year to 18%,
     21% and 31% for those with 2, 3 and 4 or more.
   - Patients with 2 or more prior admissions are 14% of encounters but account for 27% of
     all 30-day readmissions.
   - The ORs hold under naive, first-encounter, GEE and MICE models (Fig. 3).
   - → **Recommendation (management, discharge team):** flag patients with 2 or more prior
     admissions, or those discharged to another facility, for a care-transition nurse and a
     follow-up call.
2. **HbA1c testing has a modest association with lower readmission that depends on the
   diagnosis**, as in Strack et al.
   - The link is clear for respiratory, diabetes and injury admissions (OR 0.60–0.80).
   - There is no link for circulatory admissions.
   - → **Recommendation (diabetes care lead):** pilot routine HbA1c testing in those diagnosis
     groups and measure the effect. The evidence is observational, so a pilot with evaluation
     is safer than a hospital-wide mandate.
3. **Changing diabetes medication during the stay is not, by itself, associated with
   readmission** after confounding is balanced (IPTW OR 0.97, 0.91–1.04).
   - → Keep the medication review at discharge for clinical reasons, but do not count on it to
     reduce readmissions.
4. **The risk score is well calibrated but only moderately discriminating** (AUC 0.66).
   - → Use it to rank patients for limited nurse capacity (for example the top 20%), not as a
     yes/no diagnostic.

![Figure 7. Storytelling slide. User: hospital management · Question: what is the one takeaway? · Decision: approve a care-transition protocol for patients with 2+ prior admissions.](../viz/figures/fig7_story_slide.png)

*Figure 7. Storytelling slide. User: hospital management · Question: what is the one takeaway? · Decision: approve a care-transition protocol for patients with 2+ prior admissions.*

## 6. Limitations
- **Observational design.** Unmeasured confounding remains: disease severity, adherence and
  social factors.
- **Readmissions are under-counted.** Readmissions to hospitals outside the network are not
  observed.
- **No hospital identifier or dates.** We cannot adjust for hospital and cannot study trends;
  1999–2008 practice may differ from today.
- **Visit order is assumed.** Order within a patient is taken from `encounter_id`.
- **Subgroups are underpowered.** Several race and diagnosis subgroups are underpowered
  (Section 3.2).
- **No mixed model.** The mixed-effects model was not fitted (memory). GEE and the
  first-encounter analysis cover the correlated-data question.

## 7. Reproducibility
```bash
uv venv --python 3.11 .venv && uv pip install -r requirements.txt   # or pip
python run_all.py                  # raw data -> warehouse -> results -> figures (~2 min)
streamlit run dashboard/app.py     # interactive dashboard
```
- **Seeds.** All random steps use seed 42: MICE draws and bootstrap, the train/test split,
  and the AUC bootstrap.
- **Data.** `data/` is not in git; put the two raw CSV files in `data/raw/`.

## References
- Strack B, DeShazo JP, Gennings C, et al. Impact of HbA1c measurement on hospital
  readmission rates: analysis of 70,000 clinical database patient records. *BioMed Research
  International* 2014; 781670.
- Clore J, Cios K, DeShazo J, Strack B. Diabetes 130-US Hospitals for Years 1999–2008 [Dataset].
  UCI Machine Learning Repository, 2014. doi:10.24432/C5230J.
