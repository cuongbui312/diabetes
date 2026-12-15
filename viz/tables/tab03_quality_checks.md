**Table 3. Data quality checks after cleaning**

| Dimension | Check | Result | Denominator | Note |
|---|---|---|---|---|
| Uniqueness | encounter_id is unique | Pass | 99,340 encounters | 99,340 distinct ids |
| Validity | gender is Female/Male | 100.00% | 99,340 encounters | docs/quality/quality_metrics.csv |
| Validity | age is a valid band | 100.00% | 99,340 encounters | docs/quality/quality_metrics.csv |
| Validity | time_in_hospital within 1-14 days | 100.00% | 99,340 encounters | docs/quality/quality_metrics.csv |
| Validity | A1Cresult in allowed set | 100.00% | 99,340 encounters | docs/quality/quality_metrics.csv |
| Validity | max_glu_serum in allowed set | 100.00% | 99,340 encounters | docs/quality/quality_metrics.csv |
| Validity | drug columns in {No, Steady, Up, Down} | 100.00% | 99,340 encounters | docs/quality/quality_metrics.csv |
| Validity | patient alive, not in hospice (can be readmitted) | 100.00% | 99,340 encounters | docs/quality/quality_metrics.csv |
| Outcome | readmit_30 is 0/1 and agrees with readmitted = "<30" | 100.00% | 99,340 encounters | 11,314 encounters with readmit_30 = 1 (11.39%) |
| Remaining missing values | medical_specialty | 48.94% (48,614 encounters) | 99,340 encounters | 'Missing' level in the curated table (race_cat / payer_cat / specialty_group) |
| Remaining missing values | payer_code | 39.66% (39,397 encounters) | 99,340 encounters | 'Missing' level in the curated table (race_cat / payer_cat / specialty_group) |
| Remaining missing values | race | 2.25% (2,232 encounters) | 99,340 encounters | 'Missing' level in the curated table (race_cat / payer_cat / specialty_group) |
| Remaining missing values | diag_3 | 1.43% (1,419 encounters) | 99,340 encounters | left empty in diag_3_group |
| Remaining missing values | diag_2 | 0.36% (356 encounters) | 99,340 encounters | left empty in diag_2_group |
| Remaining missing values | diag_1 | 0.02% (20 encounters) | 99,340 encounters | grouped as 'Other' in diag_group (curated table) |
| Code lookup | admission_type_id → IDS_mapping.csv | code matched: 100.0%; true value known: 89.8% | matched: 101,766 raw encounters; known: 99,340 encounters | a matched code whose description is NULL / Not Mapped / Not Available / Unknown/Invalid does not give the true value |
| Code lookup | admission_source_id → IDS_mapping.csv | code matched: 100.0%; true value known: 93.1% | matched: 101,766 raw encounters; known: 99,340 encounters | a matched code whose description is NULL / Not Mapped / Not Available / Unknown/Invalid does not give the true value |
| Code lookup | discharge_disposition_id → IDS_mapping.csv | code matched: 100.0%; true value known: 95.3% | matched: 101,766 raw encounters; known: 99,340 encounters | a matched code whose description is NULL / Not Mapped / Not Available / Unknown/Invalid does not give the true value |
| Code lookup | diag_1 → Strack disease group | in a specific group: 82.1% | 101,745 raw encounters with a code | codes outside the ranges (incl. V/E codes) are grouped as 'Other' |
| Code lookup | diag_2 → Strack disease group | in a specific group: 73.8% | 101,408 raw encounters with a code | codes outside the ranges (incl. V/E codes) are grouped as 'Other' |
| Code lookup | diag_3 → Strack disease group | in a specific group: 70.9% | 100,343 raw encounters with a code | codes outside the ranges (incl. V/E codes) are grouped as 'Other' |

Source: data/cleaned/encounters_clean.parquet; docs/quality/quality_metrics.csv and integration_log.csv (pipeline/02_integrate.py, 04_quality.py). The pandera rules of step 04 must all pass before the pipeline continues.
