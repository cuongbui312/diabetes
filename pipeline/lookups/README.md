# Lookup tables (reference data we built)

These small tables are the extra sources used in the **integration** step
(`pipeline/02_integrate.py`). Unlike `data/`, they are committed to git
because they are our own work and contain no patient data.

| File | What it maps | Source |
|---|---|---|
| `icd9_groups.csv` | ICD-9-CM code ranges → 9 disease groups. A code that is in none of the ranges is grouped as "Other". | Strack et al. (2014), Table 2 |
| `drug_classes.csv` | 23 medication columns → drug class | Standard pharmacology classes for diabetes drugs |

`IDS_mapping.csv` (admission type, discharge disposition, admission source)
ships with the dataset and stays in `data/raw/`.
