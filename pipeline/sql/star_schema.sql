-- =========================================================================
-- Star schema for the Diabetes 130-US Hospitals data (DuckDB)
-- Created by pipeline/05_load_star.py
--
--   One FACT table   : fact_encounter  (one row = one hospital encounter)
--   Six DIMENSIONS   : patient, admission, discharge, diagnosis, specialty, medication
--   Two BRIDGES      : many-to-many links (an encounter has 3 diagnoses and
--                      can have several medications)
-- Surrogate keys (*_key) are small integers created by the pipeline.
-- =========================================================================

-- ---------- Dimensions ----------------------------------------------------

-- One row per distinct (patient, race, gender, age band).
-- A patient seen at age 60-70 and later at 70-80 gets two rows: the age
-- attribute changes over time (like a type-2 slowly changing dimension).
CREATE TABLE dim_patient (
    patient_key   INTEGER PRIMARY KEY,
    patient_nbr   BIGINT  NOT NULL,       -- original patient id from the source
    race          VARCHAR NOT NULL,       -- 'Missing' when not recorded
    gender        VARCHAR NOT NULL,
    age_band      VARCHAR NOT NULL,       -- e.g. '[70-80)'
    age_group     VARCHAR NOT NULL        -- '<40', '40-59', '60-79', '80+'
);

-- One row per (admission type, admission source) combination.
CREATE TABLE dim_admission (
    admission_key           INTEGER PRIMARY KEY,
    admission_type_id       INTEGER NOT NULL,
    admission_type          VARCHAR NOT NULL,
    admission_type_group    VARCHAR NOT NULL,
    admission_source_id     INTEGER NOT NULL,
    admission_source        VARCHAR NOT NULL,
    admission_source_group  VARCHAR NOT NULL
);

CREATE TABLE dim_discharge (
    discharge_key             INTEGER PRIMARY KEY,
    discharge_disposition_id  INTEGER NOT NULL,
    discharge_disposition     VARCHAR NOT NULL,
    discharge_group           VARCHAR NOT NULL
);

-- One row per ICD-9 code (+ one 'UNKNOWN' row for missing codes).
CREATE TABLE dim_diagnosis (
    diagnosis_key  INTEGER PRIMARY KEY,
    icd9_code      VARCHAR NOT NULL,
    diag_group     VARCHAR NOT NULL       -- Strack et al. (2014) disease group
);

CREATE TABLE dim_specialty (
    specialty_key      INTEGER PRIMARY KEY,
    medical_specialty  VARCHAR NOT NULL,  -- 'Missing' when not recorded
    specialty_group    VARCHAR NOT NULL
);

CREATE TABLE dim_medication (
    medication_key  INTEGER PRIMARY KEY,
    drug            VARCHAR NOT NULL,
    drug_class      VARCHAR NOT NULL
);

-- ---------- Fact ------------------------------------------------------------

CREATE TABLE fact_encounter (
    encounter_id        BIGINT  PRIMARY KEY,
    patient_key         INTEGER NOT NULL REFERENCES dim_patient (patient_key),
    admission_key       INTEGER NOT NULL REFERENCES dim_admission (admission_key),
    discharge_key       INTEGER NOT NULL REFERENCES dim_discharge (discharge_key),
    diagnosis_key       INTEGER NOT NULL REFERENCES dim_diagnosis (diagnosis_key),  -- primary diagnosis
    specialty_key       INTEGER NOT NULL REFERENCES dim_specialty (specialty_key),
    -- measures (numbers we can sum / average)
    time_in_hospital    INTEGER,          -- days, 1-14
    num_lab_procedures  INTEGER,
    num_procedures      INTEGER,
    num_medications     INTEGER,
    number_outpatient   INTEGER,          -- visits in the year before the encounter
    number_emergency    INTEGER,
    number_inpatient    INTEGER,
    number_diagnoses    INTEGER,
    -- degenerate attributes (describe the encounter itself)
    a1c_result          VARCHAR,          -- 'Not measured', 'Norm', '>7', '>8'
    max_glu_serum       VARCHAR,
    med_change          BOOLEAN,          -- diabetes medication changed during stay
    diabetes_med        BOOLEAN,          -- any diabetes medication prescribed
    readmit_30          INTEGER           -- outcome: 1 = readmitted within 30 days
);

-- ---------- Bridges (many-to-many) ----------------------------------------

-- The three diagnosis codes of each encounter (position 1 = primary).
CREATE TABLE bridge_encounter_diagnosis (
    encounter_id   BIGINT  NOT NULL REFERENCES fact_encounter (encounter_id),
    diagnosis_key  INTEGER NOT NULL REFERENCES dim_diagnosis (diagnosis_key),
    position       INTEGER NOT NULL      -- 1, 2 or 3
);

-- Diabetes drugs given in each encounter (only drugs with a value other than 'No').
CREATE TABLE bridge_encounter_medication (
    encounter_id    BIGINT  NOT NULL REFERENCES fact_encounter (encounter_id),
    medication_key  INTEGER NOT NULL REFERENCES dim_medication (medication_key),
    dose_status     VARCHAR NOT NULL     -- 'Steady', 'Up' or 'Down'
);
