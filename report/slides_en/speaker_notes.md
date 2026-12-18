# Speaker notes: 30-day readmission in patients with diabetes

## Slide 1. Prior-year hospital admissions and 30-day readmission in patients with diabetes

(0:00–0:30) Good morning. Our topic is how the number of hospital admissions in the previous year relates to readmission within 30 days among patients with diabetes. The talk has seven parts: context, the data, system overview, the data management process, OLAP queries, the results, and how they can be used.

## Slide 2. Diabetes: common, and often in hospital

(0:30–1:15) First, a few words on the disease. Diabetes is persistently high blood glucose caused by a lack of insulin or resistance to it; type 2 accounts for over 90% of cases. According to the IDF, about 589 million adults had diabetes in 2024, 1 in 9, with 853 million projected for 2050, and 252 million do not know they have it. It is monitored with the HbA1c test, which reflects blood glucose over 2 to 3 months; in our data most encounters had no HbA1c test. What matters for our topic: patients with diabetes are readmitted within 30 days more often, about 14 to 23%, against 8.5 to 13.5% for all hospitalized patients.

## Slide 3. The problem and its users

(1:15–2:15) Readmission within 30 days is a key quality indicator: it is costly and often shows that the transition after discharge did not go well. Patients with diabetes are at high risk. A hospital cannot follow everyone closely, so it needs a simple criterion that is available at discharge. We have three users: the quality manager, the discharge team and the diabetes care lead. Every product of our team (figures, tables, the dashboard) answers a question from one of these users and supports a specific decision.

## Slide 4. Research question

(2:15–3:00) The question: is the number of inpatient admissions in the previous 12 months associated with readmission within 30 days, after adjusting for age? The unit of analysis is the encounter. The exposure has four groups, with zero admissions as the reference. The outcome is readmission in under 30 days. The model is logistic regression, and because one patient can have several encounters, the confidence intervals use cluster-robust standard errors by patient. We chose this variable because it is already in the record and needs no extra test.

## Slide 5. Data: availability, quality and coverage

(3:00–3:30) The data are public on UCI, extracted from the Health Facts electronic health record warehouse: 101,766 encounters of 71,518 patients in 130 hospitals. The three variables of the main question are 100% complete. The cards below summarise three kinds of missing values; the next two slides look at the raw data in detail. There is no hospital identifier, so there is no comparison between hospitals and no map.

## Slide 6. Raw data: uniqueness and the outcome

(3:30–4:00) The raw data have 50 columns, no duplicated encounter_id and no fully duplicated rows. The original outcome variable readmitted has three values: within 30 days 11.16%, after 30 days 34.93% and not readmitted 53.91%. Our outcome is readmit_30, equal to 1 only for readmission within 30 days; readmission after 30 days counts as 0.

## Slide 7. Raw data: missing values and repeated patients

(4:00–4:45) Two charts that assess the raw data. On the left, three different kinds of missing values: truly missing, such as weight at 96.9% and specialty at 49.1%; administrative “unknown” codes, such as admission type at 10.2%; and tests that were not done, such as HbA1c at 83.3%. The third kind is not missing data but information, so it is kept as a category of its own. On the right, 16,773 patients have two or more encounters, and these encounters are 46.2% of all encounters, so the data are correlated; that is why the confidence intervals use cluster-robust standard errors by patient.

## Slide 8. System architecture: from raw CSV to analytics

(4:45–5:30) Before walking through each data-engineering step, here is the overall system architecture. The platform has four layers packaged with Docker Compose. Raw CSVs from UCI enter through the FastAPI Swagger service, which validates the schema and stores immutable versions in MinIO across raw, cleaned and curated zones. A manual trigger or MinIO webhook invokes the Python ETL and Pandera quality pipeline, loading the validated star schema into PostgreSQL with full run lineage while syncing DuckDB for low-latency OLAP queries. Downstream, statsmodels computes the main results table and Streamlit serves four user-focused tabs read-only.

## Slide 9. Four Docker services and an event-driven ETL flow

(5:30–6:15) The runtime stack runs four Docker Compose services: FastAPI Swagger on port 8000, MinIO object storage on ports 9000 and 9001, PostgreSQL 16 on port 5432, and the Streamlit dashboard on port 8501. Every raw upload gets a version ID and manifest in MinIO; triggering the ETL runs profiling, integration, cleaning and Pandera gates, loads both PostgreSQL and DuckDB, and logs full lineage in etl_run. Everything starts with one docker compose command, or runs locally offline with python run_all.py.

## Slide 10. Six steps, one script each, fully re-runnable

(4:45–5:30) The process follows the standard steps: collection, integration, cleaning, quality assurance, storage, and preparation for analysis. Each step is its own script, can be re-run, and stops on error. Integration: administrative codes decoded with IDS_mapping (100% matched), ICD-9 codes grouped with the exact ranges of the Strack paper, 23 drug columns assigned to drug classes. Data are split into raw, cleaned and curated zones plus the DuckDB warehouse. Everything re-runs with one command or through Docker.

## Slide 11. Integration: three reference sources

(5:30–6:15) Integration joins the raw data with three reference sources. IDS_mapping decodes the administrative codes; all three joins match 100%. ICD-9 codes are grouped with the exact ranges of Strack 2014; 82.1% of primary diagnoses fall into a specific group. The 23 drug columns are assigned to drug classes. One distinction matters: a matched code does not mean the true value is known; some administrative codes have a NULL or Not Mapped description, so they go to Other / unknown.

## Slide 12. Cleaning and quality assurance

(6:15–7:00) Two rules remove rows: 3 encounters with unknown gender, and 2,423 encounters where the patient died or was discharged to hospice, because these patients cannot be readmitted and keeping them would bias the rate. The other rules do not change the row count. Final sample: 99,340 encounters of 69,987 patients. Quality is checked on four dimensions: completeness, validity, consistency and uniqueness. The pandera rules are mandatory: if one fails, the pipeline stops, so bad data never reach the analysis.

## Slide 13. Quality assurance: four dimensions

(7:00–7:45) Step 4 measures quality on four dimensions, uniqueness, validity, consistency and completeness, before and after cleaning. After cleaning, every validity check passes 100%; the share of patients who can be readmitted rises from 97.62% to 100% because of rule R2. Gender and race agree across a patient’s encounters 99.99% and 99.6% of the time. The pandera rules are mandatory: if one fails, the pipeline stops, so faulty data never reach the analysis.

## Slide 14. Missing values before and after cleaning

(7:45–8:15) Missing values before and after cleaning. The weight column is dropped. The other columns barely change because we do not impute during cleaning; specialty and payer keep a separate Missing level. The variables of the main question have no missing values.

## Slide 15. A star schema data warehouse in DuckDB

(8:15–9:00) The clean data are loaded into a DuckDB warehouse with a star schema. The grain of the fact table is one encounter. Five dimensions describe the patient, admission, discharge, diagnosis and specialty. Many-to-many relationships, such as three diagnoses or several drugs per encounter, go through bridge tables so fact rows are not duplicated. DuckDB enforces the primary and foreign keys; the dashboard opens the warehouse read-only.

## Slide 16. Roll-up: readmission by discharge group

(9:00–9:45) The warehouse answers the quality manager’s operational questions. Rolling up the 99,340 encounters to 5 discharge groups, transfer to another hospital or rehab has the highest rate, 20.9%, almost twice the overall rate. Home is the lowest at 9.3% and also the largest group. These rates are descriptive and unadjusted: differences may reflect different patients.

## Slide 17. Drill-down: inside “Other hospital / rehab”

(9:45–10:30) Drilling down into the highest-rate group by detailed destination. The two largest destinations are transfer to a rehab facility, 27.7% on almost 2,000 encounters, and transfer to another short-term hospital, 16.1% on more than 2,100: this is where reviewing hand-over procedures would have the most effect. Psychiatric transfers have a high rate but few encounters; very small groups are not used for conclusions. The detailed levels add up to exactly 5,887, matching the parent group.

## Slide 18. Slice and dice: one or several dimensions

(10:30–11:15) Two more OLAP operations. Slice: cut the warehouse on one value, here a primary circulatory diagnosis. The early readmission rate is almost the same with and without HbA1c measurement, and only 17.6% were measured. Dice: filter on several dimensions at once, emergency admissions by age group and admission source. There are no empty cells; cells with enough encounters range from 10 to 13%, highest at age 80 and over. The higher cells are small and have wide CIs.

## Slide 19. Pivot through the bridge table: drug classes

(11:15–11:45) The pivot goes through the medication bridge table, so one encounter can be in several drug classes and each pair is counted once. Insulin and meglitinide have the highest rates, metformin lower. These differences reflect how sick the patients on each drug are, not the effect of the drugs.

## Slide 20. Methods

(11:45–12:30) Methods. The sample is all 99,340 cleaned encounters. The exposure is prior-year admissions in 4 groups, with 0 as the reference. Logistic regression in statsmodels: the crude OR has the exposure only, the adjusted OR adds age in 10-year bands. Because 46.2% of encounters belong to patients with several encounters, the confidence intervals use cluster-robust standard errors by patient. The sample is large enough: even the smallest group has almost 1,800 events.

## Slide 21. The rate rises with prior-year admissions

(12:30–13:30) This is the main results table. The early readmission rate rises steadily: 8.59% in the zero group, then 13.25%, 17.93% and 26.40% in the group with three or more admissions. Crude and age-adjusted ORs are almost identical. The ≥3 group has 3.83 times the odds of early readmission of the zero group, with a confidence interval of 3.56 to 4.12. Confidence intervals use cluster-robust standard errors by patient because one person can have several encounters.

## Slide 22. Highest risk is not where most cases are

(13:30–14:15) Two views. On the left is risk: the rate climbs step by step, and in the group with three or more admissions about one patient in four comes back within 30 days. On the right is burden: the absolute number of cases is highest in the zero group, half of all cases, simply because that group is the largest. Decision: prioritise follow-up for patients with many prior admissions, but do not rely on this flag alone. Targeting patients with at least one prior admission, a third of encounters, covers about half of the cases.

## Slide 23. A dose–response pattern, not explained by age

(14:15–15:00) The forest plot is on a log scale. Compared with the zero group, the age-adjusted ORs are 1.61, 2.30 and 3.83: a clear dose–response pattern. All confidence intervals lie above 1 and adjacent groups do not overlap. The grey circles (crude) and blue squares (adjusted) almost coincide, which means age does not explain the association. Note: an OR compares odds, not risks; the crude rate ratio between the ≥3 and zero groups is about 3.1.

## Slide 24. Prior-year admissions are a simple screening flag, available at discharge

(15:00–15:30) The key message: the number of admissions in the previous year is a simple screening flag, available at discharge, that separates risk levels clearly. But it cannot be the only criterion, because the zero group still accounts for half of early readmissions.

## Slide 25. Dashboard: one tab per user

(15:30–16:45) The dashboard demo. Each tab opens with a box stating the user, the question and the decision. The Main result tab is for the diabetes care lead and the discharge team: headline numbers, rates with confidence intervals, the forest plot and the results table. The Explore by group tab is for the quality manager: filter by age, admission type and source, discharge destination, diagnosis and specialty; roll up, then drill down, with sum checks and small groups hidden. The Data quality tab: the raw-data assessment, cleaning steps, missing rates and the quality checks. (If time allows, open the dashboard and drill down into the Other hospital / rehab group.)

## Slide 26. Implications for each user

(16:45–17:30) Interpretation and implications. Prior-year admissions may stand for disease severity, comorbidity, self-management and support at home. For the discharge team: patients with two or more, at 18 to 26%, should get priority follow-up. For the quality manager: the flag of one or more admissions targets a third of encounters but covers almost half of the cases, and hand-overs to rehab facilities should be reviewed. For the diabetes care lead: the evidence is enough to add it to the screening criteria, but whether an intervention works needs its own study.

## Slide 27. Limitations to state clearly

(17:30–18:30) Six limitations. This is an observational study, so it shows associations only. The model adjusts for age only, as the question defines, so factors such as diagnoses or comorbidities may still confound. The OR is larger than the risk ratio when the outcome is not rare. The outcome includes only readmissions recorded in the system. The data have no hospital identifier and are old.

## Slide 28. conclusion

(18:30–19:30) Three points to sum up. One, a reproducible data management process from raw data to a star schema, with data reliable enough for the question. Two, the early readmission rate rises from 8.59% to 26.40%, with an age-adjusted OR up to 3.83, not explained by age. Three, we recommend using prior-year admissions as a flag to prioritise follow-up, alongside other criteria, and reviewing handovers for patients discharged to rehab. Thank you; we welcome your questions. (About one minute left for questions.)
