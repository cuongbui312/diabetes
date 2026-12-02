# Star schema: `data/warehouse.duckdb`

Built by `pipeline/05_load_star.py`. The DDL is in `pipeline/sql/star_schema.sql`.
Example OLAP queries (roll-up, drill-down, slice, dice, and a pivot through a bridge
table) and their results are in `docs/olap_examples.md`.

The source, the Health Facts EHR warehouse, is itself a fact–dimension schema of 41
tables. We receive a flattened export of one row per encounter and rebuild a smaller
star schema from it. This is the OLTP → OLAP step from the lecture.

```mermaid
erDiagram
    fact_encounter }o--|| dim_patient   : patient_key
    fact_encounter }o--|| dim_admission : admission_key
    fact_encounter }o--|| dim_discharge : discharge_key
    fact_encounter }o--|| dim_diagnosis : "diagnosis_key (primary)"
    fact_encounter }o--|| dim_specialty : specialty_key
    fact_encounter ||--o{ bridge_encounter_diagnosis  : encounter_id
    fact_encounter ||--o{ bridge_encounter_medication : encounter_id
    bridge_encounter_diagnosis  }o--|| dim_diagnosis  : diagnosis_key
    bridge_encounter_medication }o--|| dim_medication : medication_key

    fact_encounter {
        BIGINT encounter_id PK
        INT patient_key FK
        INT admission_key FK
        INT discharge_key FK
        INT diagnosis_key FK
        INT specialty_key FK
        INT time_in_hospital
        INT num_lab_procedures
        INT num_procedures
        INT num_medications
        INT number_outpatient
        INT number_emergency
        INT number_inpatient
        INT number_diagnoses
        VARCHAR a1c_result
        VARCHAR max_glu_serum
        BOOL med_change
        BOOL diabetes_med
        INT readmit_30
    }
    dim_patient {
        INT patient_key PK
        BIGINT patient_nbr
        VARCHAR race
        VARCHAR gender
        VARCHAR age_band
        VARCHAR age_group
    }
    dim_admission {
        INT admission_key PK
        INT admission_type_id
        VARCHAR admission_type
        VARCHAR admission_type_group
        INT admission_source_id
        VARCHAR admission_source
        VARCHAR admission_source_group
    }
    dim_discharge {
        INT discharge_key PK
        INT discharge_disposition_id
        VARCHAR discharge_disposition
        VARCHAR discharge_group
    }
    dim_diagnosis {
        INT diagnosis_key PK
        VARCHAR icd9_code
        VARCHAR diag_group
    }
    dim_specialty {
        INT specialty_key PK
        VARCHAR medical_specialty
        VARCHAR specialty_group
    }
    dim_medication {
        INT medication_key PK
        VARCHAR drug
        VARCHAR drug_class
    }
    bridge_encounter_diagnosis {
        BIGINT encounter_id FK
        INT diagnosis_key FK
        INT position
    }
    bridge_encounter_medication {
        BIGINT encounter_id FK
        INT medication_key FK
        VARCHAR dose_status
    }
```

## Table sizes after loading

| Table | Rows | Grain (one row = …) |
|---|---:|---|
| fact_encounter | 99,340 | one hospital encounter |
| dim_patient | 71,750 | one patient at one age band (a patient whose age band changes gets a second row) |
| dim_admission | 64 | one combination of admission type and admission source |
| dim_discharge | 21 | one discharge disposition |
| dim_diagnosis | 913 | one ICD-9 code, plus one *UNKNOWN* member |
| dim_specialty | 73 | one admitting specialty, including *Missing* |
| dim_medication | 21 | one diabetes drug |
| bridge_encounter_diagnosis | 296,225 | one diagnosis (position 1–3) of one encounter |
| bridge_encounter_medication | 117,953 | one drug actually given in one encounter |

## Design choices
- **Surrogate keys.** Dimensions use small integer keys, and DuckDB enforces the
  primary-key and foreign-key constraints.
- **Unknown members.** A missing value points to an explicit *UNKNOWN* or *Missing*
  row instead of a NULL key, so inner joins never lose encounters.
- **Bridges.** An encounter has up to 3 diagnoses and several drugs. These are
  many-to-many relationships, so they go in bridge tables rather than in 23 or more
  wide columns on the fact table.
- **Degenerate attributes.** HbA1c result, glucose result and the medication-change
  flag describe the encounter itself, so they stay on the fact table.
