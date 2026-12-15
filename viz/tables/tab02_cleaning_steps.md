**Table 2. Cleaning steps**

| Rule | Action | Type | Encounters before | Encounters removed | Encounters after | Detail (log) |
|---|---|---|---:|---:|---:|---|
| R1 | Remove encounters with gender 'Unknown/Invalid' | Remove encounters | 101,766 | 3 | 101,763 | gender not recorded |
| R2 | Remove encounters discharged as expired or to hospice | Remove encounters | 101,763 | 2,423 | 99,340 | discharge_disposition_id in [11, 13, 14, 19, 20, 21] |
| R3 | Drop column weight (96.9% missing) | Drop column | 99,340 | 0 (no change) | 99,340 | 96.9% missing |
| R4 | Drop constant columns (examide, citoglipton, class_unclassified) | Drop column | 99,340 | 0 (no change) | 99,340 | examide, citoglipton, class_unclassified |
| R5 | Relabel 'None' as 'Not measured' (A1Cresult, max_glu_serum) | Relabel | 99,340 | 0 (no change) | 99,340 | A1Cresult, max_glu_serum |
| R6 | Create outcome readmit_30 = 1 if readmitted = "<30" | Create variable | 99,340 | 0 (no change) | 99,340 | 11.39% readmitted <30 days |

Source: docs/quality/cleaning_log.csv, written by pipeline/03_clean.py.
