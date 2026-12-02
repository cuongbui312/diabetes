"""
Step 05 — Load the cleaned data into a DuckDB star schema (Pair A).

How it works:
  1. Build each dimension table in pandas: take the distinct values and give
     each row a surrogate key (1, 2, 3 ...).
  2. Build the fact table: look up the surrogate keys for every encounter.
  3. Create the tables in DuckDB with pipeline/sql/star_schema.sql
     (primary and foreign keys are enforced by DuckDB) and insert the rows.
  4. Run the example OLAP queries in pipeline/sql/olap_examples.sql and save
     their results to docs/olap_examples.md.

Reads : data/cleaned/encounters_clean.parquet, pipeline/lookups/drug_classes.csv
Writes: data/warehouse.duckdb, docs/olap_examples.md

Run   : python pipeline/05_load_star.py
"""
from pathlib import Path

import duckdb
import pandas as pd

import groupings as g
from common import (CLEAN_FILE, DOCS_DIR, LOOKUP_DIR, MEDICATION_COLUMNS,
                    WAREHOUSE_PATH)

SQL_DIR = Path(__file__).parent / "sql"


def add_surrogate_key(dim: pd.DataFrame, key_name: str) -> pd.DataFrame:
    """Sort the dimension and number its rows 1..n as the surrogate key."""
    dim = dim.sort_values(list(dim.columns)).reset_index(drop=True)
    dim.insert(0, key_name, range(1, len(dim) + 1))
    return dim


# ---------------------------------------------------------------------------
# 1. Dimensions
# ---------------------------------------------------------------------------
def build_dimensions(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    dims = {}

    patient = pd.DataFrame({
        "patient_nbr": df["patient_nbr"],
        "race": g.race_category(df["race"]),
        "gender": df["gender"],
        "age_band": df["age"].astype(str),
        "age_group": g.age_group(df["age"]),
    }).drop_duplicates()
    dims["dim_patient"] = add_surrogate_key(patient, "patient_key")

    admission = pd.DataFrame({
        "admission_type_id": df["admission_type_id"],
        "admission_type": df["admission_type"],
        "admission_type_group": g.admission_type_group(df["admission_type_id"]),
        "admission_source_id": df["admission_source_id"],
        "admission_source": df["admission_source"],
        "admission_source_group": g.admission_source_group(df["admission_source_id"]),
    }).drop_duplicates()
    dims["dim_admission"] = add_surrogate_key(admission, "admission_key")

    discharge = pd.DataFrame({
        "discharge_disposition_id": df["discharge_disposition_id"],
        "discharge_disposition": df["discharge_disposition"],
        "discharge_group": g.discharge_group(df["discharge_disposition_id"]),
    }).drop_duplicates()
    dims["dim_discharge"] = add_surrogate_key(discharge, "discharge_key")

    # Every ICD-9 code from the three diagnosis positions, plus an UNKNOWN member
    codes = pd.concat([
        df[[f"diag_{i}", f"diag_{i}_group"]].set_axis(["icd9_code", "diag_group"], axis=1)
        for i in (1, 2, 3)
    ]).dropna().drop_duplicates("icd9_code")
    unknown = pd.DataFrame({"icd9_code": ["UNKNOWN"], "diag_group": ["Unknown"]})
    dims["dim_diagnosis"] = add_surrogate_key(pd.concat([codes, unknown]), "diagnosis_key")

    specialty = pd.DataFrame({
        "medical_specialty": df["medical_specialty"].fillna("Missing"),
        "specialty_group": g.specialty_group(df["medical_specialty"]),
    }).drop_duplicates()
    dims["dim_specialty"] = add_surrogate_key(specialty, "specialty_key")

    drugs = pd.read_csv(LOOKUP_DIR / "drug_classes.csv")[["drug", "drug_class"]]
    drugs = drugs[drugs["drug"].isin(df.columns)]          # only drugs kept by cleaning
    dims["dim_medication"] = add_surrogate_key(drugs, "medication_key")
    return dims


# ---------------------------------------------------------------------------
# 2. Fact and bridge tables
# ---------------------------------------------------------------------------
def build_fact(df: pd.DataFrame, dims: dict[str, pd.DataFrame]) -> pd.DataFrame:
    # Recreate the dimension attributes on each encounter, then merge to get the key.
    f = df.copy()
    f["race"] = g.race_category(f["race"])
    f["age_band"] = f["age"].astype(str)
    f["medical_specialty"] = f["medical_specialty"].fillna("Missing")
    f["icd9_code"] = f["diag_1"].fillna("UNKNOWN")

    f = f.merge(dims["dim_patient"][["patient_key", "patient_nbr", "race", "gender", "age_band"]],
                on=["patient_nbr", "race", "gender", "age_band"], how="left")
    f = f.merge(dims["dim_admission"][["admission_key", "admission_type_id", "admission_source_id"]],
                on=["admission_type_id", "admission_source_id"], how="left")
    f = f.merge(dims["dim_discharge"][["discharge_key", "discharge_disposition_id"]],
                on="discharge_disposition_id", how="left")
    f = f.merge(dims["dim_diagnosis"][["diagnosis_key", "icd9_code"]], on="icd9_code", how="left")
    f = f.merge(dims["dim_specialty"][["specialty_key", "medical_specialty"]],
                on="medical_specialty", how="left")

    fact = pd.DataFrame({
        "encounter_id": f["encounter_id"],
        "patient_key": f["patient_key"],
        "admission_key": f["admission_key"],
        "discharge_key": f["discharge_key"],
        "diagnosis_key": f["diagnosis_key"],
        "specialty_key": f["specialty_key"],
        "time_in_hospital": f["time_in_hospital"],
        "num_lab_procedures": f["num_lab_procedures"],
        "num_procedures": f["num_procedures"],
        "num_medications": f["num_medications"],
        "number_outpatient": f["number_outpatient"],
        "number_emergency": f["number_emergency"],
        "number_inpatient": f["number_inpatient"],
        "number_diagnoses": f["number_diagnoses"],
        "a1c_result": f["A1Cresult"],
        "max_glu_serum": f["max_glu_serum"],
        "med_change": f["change"] == "Ch",
        "diabetes_med": f["diabetesMed"] == "Yes",
        "readmit_30": f["readmit_30"].astype(int),
    })
    # Every encounter must have found every key
    assert fact.notna().all().all(), "some encounters did not match a dimension row"
    assert len(fact) == len(df), "a merge duplicated encounters"
    return fact


def build_bridges(df: pd.DataFrame, dims: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    # Diagnoses: wide (diag_1, diag_2, diag_3) -> long (encounter, code, position)
    diag_long = pd.concat([
        pd.DataFrame({"encounter_id": df["encounter_id"], "icd9_code": df[f"diag_{i}"], "position": i})
        for i in (1, 2, 3)
    ]).dropna(subset=["icd9_code"])
    diag_bridge = diag_long.merge(dims["dim_diagnosis"], on="icd9_code")[
        ["encounter_id", "diagnosis_key", "position"]]

    # Medications: wide (one column per drug) -> long, keep only drugs actually given
    drugs = [d for d in MEDICATION_COLUMNS if d in df.columns]
    med_long = df.melt(id_vars="encounter_id", value_vars=drugs,
                       var_name="drug", value_name="dose_status")
    med_long = med_long[med_long["dose_status"] != "No"]
    med_bridge = med_long.merge(dims["dim_medication"], on="drug")[
        ["encounter_id", "medication_key", "dose_status"]]

    return {"bridge_encounter_diagnosis": diag_bridge.sort_values(["encounter_id", "position"]),
            "bridge_encounter_medication": med_bridge.sort_values("encounter_id")}


# ---------------------------------------------------------------------------
# 3. Load into DuckDB
# ---------------------------------------------------------------------------
def load(tables: dict[str, pd.DataFrame]) -> duckdb.DuckDBPyConnection:
    WAREHOUSE_PATH.unlink(missing_ok=True)            # rebuild from scratch every run
    con = duckdb.connect(str(WAREHOUSE_PATH))
    con.execute((SQL_DIR / "star_schema.sql").read_text())   # CREATE TABLE statements

    # Insert dimensions first, then the fact, then bridges (foreign-key order).
    for name, table in tables.items():
        con.register("incoming", table)
        columns = ", ".join(table.columns)
        con.execute(f"INSERT INTO {name} ({columns}) SELECT {columns} FROM incoming")
        # (con.sql(...) is used for SELECT queries below; con.execute for DDL/INSERT)
        con.unregister("incoming")
        print(f"  {name:<30} {len(table):>8,} rows")
    return con


def run_olap_examples(con: duckdb.DuckDBPyConnection) -> None:
    """Run each query in olap_examples.sql and write the results as Markdown."""
    text = (SQL_DIR / "olap_examples.sql").read_text()
    blocks = text.split("-- name:")[1:]               # one block per query
    out = ["# Example OLAP queries on the star schema", "",
           "Generated by `pipeline/05_load_star.py` from `pipeline/sql/olap_examples.sql`.", ""]
    for block in blocks:
        name, rest = block.split("\n", 1)
        purpose = rest.split("\n", 1)[0].replace("-- purpose:", "").strip()
        sql = rest.split("\n", 1)[1].strip()
        result = con.sql(sql).df()
        out += [f"## {name.strip()}", f"*{purpose}*", "", "```sql", sql, "```", "",
                result.to_markdown(index=False), ""]
    (DOCS_DIR / "olap_examples.md").write_text("\n".join(out), encoding="utf-8")


def main() -> None:
    df = pd.read_parquet(CLEAN_FILE)
    print(f"Building star schema from {len(df):,} encounters")
    dims = build_dimensions(df)
    fact = build_fact(df, dims)
    bridges = build_bridges(df, dims)

    con = load({**dims, "fact_encounter": fact, **bridges})

    # Quick check: the warehouse gives the same readmission rate as the Parquet file
    rate_db = con.sql("SELECT AVG(readmit_30) FROM fact_encounter").fetchall()[0][0]
    assert abs(rate_db - df["readmit_30"].mean()) < 1e-12
    print(f"  readmission rate in warehouse: {rate_db:.2%} (matches cleaned file)")

    run_olap_examples(con)
    con.close()
    print(f"Written: {WAREHOUSE_PATH}, {DOCS_DIR / 'olap_examples.md'}")


if __name__ == "__main__":
    main()
