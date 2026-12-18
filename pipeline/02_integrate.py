"""
Step 02 — Integrate the raw data with the reference tables (Pair A).

What happens here (raw zone -> cleaned zone):
  1. Read the raw CSV, turn "?" into a real missing value and give columns proper types.
  2. Join IDS_mapping.csv to decode admission_type_id, discharge_disposition_id and
     admission_source_id into readable labels.
  3. Map the ICD-9 codes diag_1/2/3 to disease groups (lookups/icd9_groups.csv).
  4. Summarise the 23 medication columns by drug class (lookups/drug_classes.csv).
  5. Log how many rows matched each join.

No rows are removed in this step: cleaning happens in step 03.

Reads : data/raw/*.csv, pipeline/lookups/*.csv
Writes: data/cleaned/encounters_decoded.parquet
        docs/quality/integration_log.csv

Run   : python pipeline/02_integrate.py
"""
import numpy as np
import pandas as pd

from common import (DECODED_FILE, LOOKUP_DIR, MEDICATION_COLUMNS, MISSING_MARKER,
                    QUALITY_DIR, RAW_DATA_FILE, AGE_BANDS, make_output_folders,
                    read_ids_mapping)

# Columns that hold whole numbers in the raw file
INTEGER_COLUMNS = [
    "encounter_id", "patient_nbr", "admission_type_id", "discharge_disposition_id",
    "admission_source_id", "time_in_hospital", "num_lab_procedures", "num_procedures",
    "num_medications", "number_outpatient", "number_emergency", "number_inpatient",
    "number_diagnoses",
]

# IDS_mapping descriptions that actually mean "we do not know".
UNKNOWN_LABELS = {"NULL", "Not Mapped", "Not Available", "Unknown/Invalid"}

# Rows we log for the integration report
integration_log: list[dict] = []


def log_join(name: str, n_rows: int, n_matched: int, note: str = "") -> None:
    """Remember how many rows found a match in a lookup table."""
    integration_log.append({
        "join": name, "rows": n_rows, "matched": n_matched,
        "unmatched": n_rows - n_matched,
        "pct_matched": round(100 * n_matched / n_rows, 2), "note": note,
    })
    print(f"  {name:<40} matched {n_matched:,}/{n_rows:,}")


# ---------------------------------------------------------------------------
# 1. Read and type the raw data
# ---------------------------------------------------------------------------
def read_raw() -> pd.DataFrame:
    """Read the raw CSV, treat '?' as missing and set column types."""
    df = pd.read_csv(RAW_DATA_FILE, na_values=[MISSING_MARKER],
                     keep_default_na=False, dtype=str)
    # keep_default_na=False matters: the text "None" in A1Cresult must stay "None"
    # (= test not done), not become a missing value.
    for column in INTEGER_COLUMNS:
        df[column] = df[column].astype("int64")
    # Age bands have a natural order -> ordered categorical
    df["age"] = pd.Categorical(df["age"], categories=AGE_BANDS, ordered=True)
    return df


# ---------------------------------------------------------------------------
# 2. Decode the three ID columns with IDS_mapping.csv
# ---------------------------------------------------------------------------
def decode_ids(df: pd.DataFrame) -> pd.DataFrame:
    mapping = read_ids_mapping()
    new_names = {
        "admission_type_id": "admission_type",
        "discharge_disposition_id": "discharge_disposition",
        "admission_source_id": "admission_source",
    }
    for id_column, label_column in new_names.items():
        lookup = mapping[id_column].rename(columns={"id": id_column,
                                                    "description": label_column})
        # Codes such as "NULL" or "Not Mapped" are unknown values -> label "Unknown"
        lookup[label_column] = lookup[label_column].where(
            ~lookup[label_column].isin(UNKNOWN_LABELS), "Unknown")
        df = df.merge(lookup, on=id_column, how="left", validate="many_to_one")
        log_join(f"IDS_mapping: {id_column}", len(df), df[label_column].notna().sum())
    return df


# ---------------------------------------------------------------------------
# 3. ICD-9 codes -> disease groups
# ---------------------------------------------------------------------------
def icd9_to_group(codes: pd.Series, ranges: pd.DataFrame) -> pd.Series:
    """
    Turn ICD-9 codes (text such as "428", "250.83", "V57") into disease groups.

    - Codes starting with V or E are supplementary codes -> "Other".
    - Numeric codes are compared with the ranges in icd9_groups.csv.
    - A numeric code in none of the ranges -> "Other".
    - A missing code stays missing.
    """
    # V and E codes cannot be converted to a number -> NaN here
    numeric = pd.to_numeric(codes, errors="coerce")
    group = pd.Series("Other", index=codes.index, dtype=object)
    for row in ranges.itertuples():
        in_range = numeric.between(row.code_from, row.code_to)
        group[in_range] = row.diag_group
    group[codes.isna()] = np.nan
    return group


def group_diagnoses(df: pd.DataFrame) -> pd.DataFrame:
    ranges = pd.read_csv(LOOKUP_DIR / "icd9_groups.csv")
    for i in (1, 2, 3):
        code_column = f"diag_{i}"
        df[f"diag_{i}_group"] = icd9_to_group(df[code_column], ranges)
        n_codes = df[code_column].notna().sum()
        n_in_named_group = (df[f"diag_{i}_group"].notna()
                            & (df[f"diag_{i}_group"] != "Other")).sum()
        log_join(f"ICD-9 groups: {code_column}", n_codes, n_in_named_group,
                 note="unmatched codes are grouped as 'Other' (incl. V/E codes)")
    return df


# ---------------------------------------------------------------------------
# 4. Medication columns -> drug-class summary
# ---------------------------------------------------------------------------
def summarise_drug_classes(df: pd.DataFrame) -> pd.DataFrame:
    """
    For each drug class add a 0/1 column "class_<name>" = patient received a
    drug of this class during the encounter (value other than "No").
    Also count the number of diabetes drugs given and how many had a dose change.
    """
    classes = pd.read_csv(LOOKUP_DIR / "drug_classes.csv")
    matched = set(classes["drug"]) & set(MEDICATION_COLUMNS)
    log_join("drug_classes: medication columns", len(MEDICATION_COLUMNS), len(matched),
             note="unit = medication column, not encounter")

    # True where the drug was prescribed in this encounter
    on_drug = df[MEDICATION_COLUMNS] != "No"
    for drug_class, drugs in classes.groupby("drug_class")["drug"]:
        column_name = "class_" + drug_class.lower().replace(" ", "_").replace("-", "_")
        df[column_name] = on_drug[list(drugs)].any(axis=1).astype("int8")

    df["n_diabetes_drugs"] = on_drug.sum(axis=1).astype("int16")
    df["n_drugs_dose_changed"] = df[MEDICATION_COLUMNS].isin(["Up", "Down"]).sum(axis=1).astype("int16")
    return df


def main() -> None:
    integration_log.clear()
    make_output_folders()
    print("Reading raw data ...")
    df = read_raw()
    n_start = len(df)

    print("Joining reference tables:")
    df = decode_ids(df)
    df = group_diagnoses(df)
    df = summarise_drug_classes(df)

    # An integration step must not add or lose rows
    assert len(df) == n_start, "a join changed the number of rows!"

    df.to_parquet(DECODED_FILE, index=False)
    pd.DataFrame(integration_log).to_csv(QUALITY_DIR / "integration_log.csv", index=False)
    print(f"Written: {DECODED_FILE}  ({len(df):,} rows, {df.shape[1]} columns)")


if __name__ == "__main__":
    main()
