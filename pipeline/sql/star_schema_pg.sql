-- =========================================================================
-- Star schema + ETL lineage tables for Diabetes 130-US Hospitals (PostgreSQL)
-- Mirrors pipeline/sql/star_schema.sql (DuckDB) so OLAP queries match 1-to-1.
-- =========================================================================

-- ---------- ETL Audit / Lineage (persists across ETL runs) ---------------

CREATE TABLE IF NOT EXISTS etl_run (
    run_id               VARCHAR(64) PRIMARY KEY,
    trigger_source       VARCHAR(32) NOT NULL,   -- 'api', 'webhook', 'cli'
    minio_bucket         VARCHAR(128) NOT NULL,
    data_object_key      VARCHAR(256) NOT NULL,
    data_version_id      VARCHAR(128),
    mapping_object_key   VARCHAR(256),
    mapping_version_id   VARCHAR(128),
    status               VARCHAR(24) NOT NULL,   -- 'PENDING', 'RUNNING', 'SUCCEEDED', 'FAILED'
    rows_raw             INTEGER,
    rows_cleaned         INTEGER,
    readmit_30_rate      DOUBLE PRECISION,
    duckdb_synced        BOOLEAN NOT NULL DEFAULT FALSE,
    analysis_ran         BOOLEAN NOT NULL DEFAULT FALSE,
    started_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at          TIMESTAMPTZ,
    error_message        TEXT
);

-- ---------- Drop & Recreate Star Schema Tables (idempotent reload) -------

DROP TABLE IF EXISTS bridge_encounter_medication;
DROP TABLE IF EXISTS bridge_encounter_diagnosis;
DROP TABLE IF EXISTS fact_encounter;
DROP TABLE IF EXISTS dim_medication;
DROP TABLE IF EXISTS dim_specialty;
DROP TABLE IF EXISTS dim_diagnosis;
DROP TABLE IF EXISTS dim_discharge;
DROP TABLE IF EXISTS dim_admission;
DROP TABLE IF EXISTS dim_patient;

-- ---------- Dimensions ---------------------------------------------------

CREATE TABLE dim_patient (
    patient_key   INTEGER PRIMARY KEY,
    patient_nbr   BIGINT  NOT NULL,
    race          VARCHAR(64) NOT NULL,
    gender        VARCHAR(32) NOT NULL,
    age_band      VARCHAR(16) NOT NULL,
    age_group     VARCHAR(16) NOT NULL
);

CREATE TABLE dim_admission (
    admission_key           INTEGER PRIMARY KEY,
    admission_type_id       INTEGER NOT NULL,
    admission_type          VARCHAR(128) NOT NULL,
    admission_type_group    VARCHAR(64) NOT NULL,
    admission_source_id     INTEGER NOT NULL,
    admission_source        VARCHAR(128) NOT NULL,
    admission_source_group  VARCHAR(64) NOT NULL
);

CREATE TABLE dim_discharge (
    discharge_key             INTEGER PRIMARY KEY,
    discharge_disposition_id  INTEGER NOT NULL,
    discharge_disposition     VARCHAR(256) NOT NULL,
    discharge_group           VARCHAR(64) NOT NULL
);

CREATE TABLE dim_diagnosis (
    diagnosis_key  INTEGER PRIMARY KEY,
    icd9_code      VARCHAR(32) NOT NULL,
    diag_group     VARCHAR(64) NOT NULL
);

CREATE TABLE dim_specialty (
    specialty_key      INTEGER PRIMARY KEY,
    medical_specialty  VARCHAR(128) NOT NULL,
    specialty_group    VARCHAR(64) NOT NULL
);

CREATE TABLE dim_medication (
    medication_key  INTEGER PRIMARY KEY,
    drug            VARCHAR(64) NOT NULL,
    drug_class      VARCHAR(64) NOT NULL
);

-- ---------- Fact ---------------------------------------------------------

CREATE TABLE fact_encounter (
    encounter_id        BIGINT  PRIMARY KEY,
    patient_key         INTEGER NOT NULL REFERENCES dim_patient (patient_key),
    admission_key       INTEGER NOT NULL REFERENCES dim_admission (admission_key),
    discharge_key       INTEGER NOT NULL REFERENCES dim_discharge (discharge_key),
    diagnosis_key       INTEGER NOT NULL REFERENCES dim_diagnosis (diagnosis_key),
    specialty_key       INTEGER NOT NULL REFERENCES dim_specialty (specialty_key),
    time_in_hospital    INTEGER,
    num_lab_procedures  INTEGER,
    num_procedures      INTEGER,
    num_medications     INTEGER,
    number_outpatient   INTEGER,
    number_emergency    INTEGER,
    number_inpatient    INTEGER,
    number_diagnoses    INTEGER,
    a1c_result          VARCHAR(32),
    max_glu_serum       VARCHAR(32),
    med_change          BOOLEAN,
    diabetes_med        BOOLEAN,
    readmit_30          INTEGER
);

-- ---------- Bridges (many-to-many) ---------------------------------------

CREATE TABLE bridge_encounter_diagnosis (
    encounter_id   BIGINT  NOT NULL REFERENCES fact_encounter (encounter_id),
    diagnosis_key  INTEGER NOT NULL REFERENCES dim_diagnosis (diagnosis_key),
    position       INTEGER NOT NULL
);

CREATE TABLE bridge_encounter_medication (
    encounter_id    BIGINT  NOT NULL REFERENCES fact_encounter (encounter_id),
    medication_key  INTEGER NOT NULL REFERENCES dim_medication (medication_key),
    dose_status     VARCHAR(32) NOT NULL
);

-- Helpful indexes for OLAP queries
CREATE INDEX idx_fact_patient   ON fact_encounter (patient_key);
CREATE INDEX idx_fact_admission ON fact_encounter (admission_key);
CREATE INDEX idx_fact_discharge ON fact_encounter (discharge_key);
CREATE INDEX idx_fact_diagnosis ON fact_encounter (diagnosis_key);
CREATE INDEX idx_fact_specialty ON fact_encounter (specialty_key);
CREATE INDEX idx_bridge_diag_enc ON bridge_encounter_diagnosis (encounter_id);
CREATE INDEX idx_bridge_med_enc  ON bridge_encounter_medication (encounter_id);
