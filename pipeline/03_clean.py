"""
Step 03 — Clean the integrated data (Pair A).

Every rule below comes from CLAUDE.md "Key data decisions". Each rule is a
small function so it is easy to read, test and switch off. The number of rows
removed by every rule is written to a cleaning log.

Rules
  R1  Remove encounters with gender "Unknown/Invalid"
  R2  Remove expired / hospice encounters (discharge id 11, 13, 14, 19, 20, 21)
  R3  Drop `weight` (about 97% missing)
  R4  Drop constant columns (examide, citoglipton)
  R5  Keep "None" in A1Cresult / max_glu_serum as its own category "Not measured"
  R6  Create the outcome: readmit_30 = 1 if readmitted == "<30", else 0

Missing values in race / payer_code / medical_specialty are NOT filled here:
they stay missing in the cleaned zone. Step 06 adds a "Missing" category for
analysis, so the missing-data analysis can still see which values were missing.

Reads : data/cleaned/encounters_decoded.parquet
Writes: data/cleaned/encounters_clean.parquet
        docs/quality/cleaning_log.csv

Run   : python pipeline/03_clean.py
"""
import pandas as pd

from common import (CLEAN_FILE, DECODED_FILE, EXCLUDED_DISCHARGE_IDS,
                    MEDICATION_COLUMNS, QUALITY_DIR, make_output_folders)

cleaning_log: list[dict] = []


def log_step(rule: str, rows_before: int, rows_after: int, detail: str) -> None:
    cleaning_log.append({"rule": rule, "rows_before": rows_before,
                         "rows_after": rows_after,
                         "rows_removed": rows_before - rows_after, "detail": detail})
    print(f"  {rule:<45} removed {rows_before - rows_after:>6,} rows -> {rows_after:,}")


# --- Row rules -------------------------------------------------------------
def remove_invalid_gender(df: pd.DataFrame) -> pd.DataFrame:
    """R1: only 3 rows; gender cannot be imputed sensibly."""
    kept = df[df["gender"] != "Unknown/Invalid"]
    log_step("R1 gender Unknown/Invalid", len(df), len(kept), "gender not recorded")
    return kept


def remove_expired_and_hospice(df: pd.DataFrame) -> pd.DataFrame:
    """R2: patients who died or went to hospice cannot be readmitted -> biased outcome."""
    kept = df[~df["discharge_disposition_id"].isin(EXCLUDED_DISCHARGE_IDS)]
    log_step("R2 expired / hospice discharge", len(df), len(kept),
             f"discharge_disposition_id in {EXCLUDED_DISCHARGE_IDS}")
    return kept


# --- Column rules ----------------------------------------------------------
def drop_weight(df: pd.DataFrame) -> pd.DataFrame:
    """R3: weight is ~97% missing -> unusable."""
    pct = 100 * df["weight"].isna().mean()
    log_step("R3 drop column weight", len(df), len(df), f"{pct:.1f}% missing")
    return df.drop(columns=["weight"])


def drop_constant_columns(df: pd.DataFrame) -> pd.DataFrame:
    """R4: a column with only one value tells us nothing."""
    constant = [c for c in df.columns if df[c].nunique(dropna=False) == 1]
    log_step("R4 drop constant columns", len(df), len(df), ", ".join(constant))
    return df.drop(columns=constant)


def label_not_measured(df: pd.DataFrame) -> pd.DataFrame:
    """
    R5: in A1Cresult and max_glu_serum the word "None" means the test was not
    done. That is information (it is the exposure we study), not missing data,
    so we give it an explicit label.
    """
    for column in ["A1Cresult", "max_glu_serum"]:
        df[column] = df[column].replace({"None": "Not measured"})
    log_step("R5 'None' -> 'Not measured'", len(df), len(df), "A1Cresult, max_glu_serum")
    return df


def add_outcome(df: pd.DataFrame) -> pd.DataFrame:
    """R6: the study outcome, readmission within 30 days (1) or not (0)."""
    df["readmit_30"] = (df["readmitted"] == "<30").astype("int8")
    log_step("R6 outcome readmit_30", len(df), len(df),
             f"{df['readmit_30'].mean():.2%} readmitted <30 days")
    return df


def main() -> None:
    cleaning_log.clear()
    make_output_folders()
    df = pd.read_parquet(DECODED_FILE)
    print(f"Start: {len(df):,} encounters")

    # The rules run in this order; each one takes and returns a DataFrame.
    for rule in [remove_invalid_gender, remove_expired_and_hospice, drop_weight,
                 drop_constant_columns, label_not_measured, add_outcome]:
        df = rule(df.copy())

    # Medication columns still present after R4
    remaining_drugs = [c for c in MEDICATION_COLUMNS if c in df.columns]
    print(f"  medication columns kept: {len(remaining_drugs)}")

    df = df.reset_index(drop=True)
    df.to_parquet(CLEAN_FILE, index=False)
    pd.DataFrame(cleaning_log).to_csv(QUALITY_DIR / "cleaning_log.csv", index=False)
    print(f"Written: {CLEAN_FILE}  ({len(df):,} rows, {df.shape[1]} columns)")


if __name__ == "__main__":
    main()
