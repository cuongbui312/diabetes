# Speaker notes: 30-day readmission in patients with diabetes

## Slide 1. Prior-year hospital admissions and 30-day readmission in patients with diabetes

(0:00–0:30) Good morning. Our topic is how the number of hospital admissions in the previous year relates to readmission within 30 days among patients with diabetes. The talk has four parts: context, the data and the data management process, the results, and how they can be used.

## Slide 2. The problem and its users

(0:30–1:30) Readmission within 30 days is a key quality indicator: it is costly and often shows that the transition after discharge did not go well. Patients with diabetes are at high risk. A hospital cannot follow everyone closely, so it needs a simple criterion that is available at discharge. We have three users: the quality manager, the discharge team and the diabetes care lead. Every product of our team (figures, tables, the dashboard) answers a question from one of these users and supports a specific decision.

## Slide 3. Research question

(1:30–2:15) The question: is the number of inpatient admissions in the previous 12 months associated with readmission within 30 days, after adjusting for age? The unit of analysis is the encounter. The exposure has four groups, with zero admissions as the reference. The outcome is readmission in under 30 days. The model is logistic regression, and because one patient can have several encounters, the confidence intervals use cluster-robust standard errors by patient. We chose this variable because it is already in the record and needs no extra test.

## Slide 4. Data: availability, quality and coverage

(2:15–3:15) The data are public on UCI, extracted from the Health Facts electronic health record warehouse: 101,766 encounters of 71,518 patients in 130 hospitals. The three variables of the main question are 100% complete. Profiling showed three different kinds of missing values: truly missing, administrative “unknown” codes, and tests that were not done. The third kind is not missing data but information. Almost half of the encounters belong to patients admitted more than once, so the data are correlated. There is no hospital identifier, so there is no comparison between hospitals and no map.

## Slide 5. Six steps, one script each, fully re-runnable

(3:15–4:15) The process follows the standard steps: collection, integration, cleaning, quality assurance, storage, and preparation for analysis. Each step is its own script, can be re-run, and stops on error. Integration: administrative codes decoded with IDS_mapping (100% matched), ICD-9 codes grouped with the exact ranges of the Strack paper, 23 drug columns assigned to drug classes. Data are split into raw, cleaned and curated zones plus the DuckDB warehouse. Everything re-runs with one command or through Docker.

## Slide 6. Cleaning and quality assurance

(4:15–5:15) Two rules remove rows: 3 encounters with unknown gender, and 2,423 encounters where the patient died or was discharged to hospice, because these patients cannot be readmitted and keeping them would bias the rate. The other rules do not change the row count. Final sample: 99,340 encounters of 69,987 patients. Quality is checked on four dimensions: completeness, validity, consistency and uniqueness. The pandera rules are mandatory: if one fails, the pipeline stops, so bad data never reach the analysis.

## Slide 7. A star schema data warehouse in DuckDB

(5:15–6:00) The clean data are loaded into a DuckDB warehouse with a star schema. The grain of the fact table is one encounter. Five dimensions describe the patient, admission, discharge, diagnosis and specialty. Many-to-many relationships, such as three diagnoses or several drugs per encounter, go through bridge tables so fact rows are not duplicated. DuckDB enforces the primary and foreign keys; the dashboard opens the warehouse read-only.

## Slide 8. Roll-up and drill-down by discharge destination

(6:00–7:00) The warehouse answers the quality manager’s operational question. Rolled up to 5 discharge destination groups, transfer to another hospital or rehab has the highest rate, 20.9%. Drilling down into this group: discharge to a rehab facility is 27.7% on almost 2,000 encounters, and transfer to another short-term hospital 16.1% on more than 2,100. This is where reviewing the handover process would have the most impact. Very small groups have wide confidence intervals and should not be over-interpreted. Sum check: the detailed rows add up to exactly 5,887. These are descriptive, unadjusted rates.

## Slide 9. The rate rises with prior-year admissions

(7:00–8:00) This is the main results table. The early readmission rate rises steadily: 8.59% in the zero group, then 13.25%, 17.93% and 26.40% in the group with three or more admissions. Crude and age-adjusted ORs are almost identical. The ≥3 group has 3.83 times the odds of early readmission of the zero group, with a confidence interval of 3.56 to 4.12. Confidence intervals use cluster-robust standard errors by patient because one person can have several encounters.

## Slide 10. Highest risk is not where most cases are

(8:00–9:00) Two views. On the left is risk: the rate climbs step by step, and in the group with three or more admissions about one patient in four comes back within 30 days. On the right is burden: the absolute number of cases is highest in the zero group, half of all cases, simply because that group is the largest. Decision: prioritise follow-up for patients with many prior admissions, but do not rely on this flag alone. Targeting patients with at least one prior admission, a third of encounters, covers about half of the cases.

## Slide 11. A dose–response pattern, not explained by age

(9:00–10:00) The forest plot is on a log scale. Compared with the zero group, the age-adjusted ORs are 1.61, 2.30 and 3.83: a clear dose–response pattern. All confidence intervals lie above 1 and adjacent groups do not overlap. The grey circles (crude) and blue squares (adjusted) almost coincide, which means age does not explain the association. Note: an OR compares odds, not risks; the crude rate ratio between the ≥3 and zero groups is about 3.1.

## Slide 12. Prior-year admissions are a simple screening flag, available at discharge

(10:00–10:45) The key message: the number of admissions in the previous year is a simple screening flag, available at discharge, that separates risk levels clearly. But it cannot be the only criterion, because the zero group still accounts for half of early readmissions.

## Slide 13. Dashboard: one tab per user

(10:45–12:00) The dashboard demo. Each tab opens with a box stating the user, the question and the decision. The Main result tab is for the diabetes care lead and the discharge team: headline numbers, rates with confidence intervals, the forest plot and the results table. The Explore by group tab is for the quality manager: filter by age, admission type and source, discharge destination, diagnosis and specialty; roll up, then drill down, with sum checks and small groups hidden. The Data quality tab: cleaning steps, missing rates and the quality checks. (If time allows, open the dashboard and drill down into the Other hospital / rehab group.)

## Slide 14. Limitations to state clearly

(12:00–13:00) Six limitations. This is an observational study, so it shows associations only. The model adjusts for age only, as the question defines, so factors such as diagnoses or comorbidities may still confound. The OR is larger than the risk ratio when the outcome is not rare. The outcome includes only readmissions recorded in the system. The data have no hospital identifier and are old.

## Slide 15. conclusion

(13:00–14:00) Three points to sum up. One, a reproducible data management process from raw data to a star schema, with data reliable enough for the question. Two, the early readmission rate rises from 8.59% to 26.40%, with an age-adjusted OR up to 3.83, not explained by age. Three, we recommend using prior-year admissions as a flag to prioritise follow-up, alongside other criteria, and reviewing handovers for patients discharged to rehab. Thank you; we welcome your questions. (About one minute left for questions.)
