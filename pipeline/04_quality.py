"""
Step 04 — Data quality assurance (Pair A).

Two parts:

A. Quality REPORT: measures four quality dimensions BEFORE cleaning
   (decoded file from step 02) and AFTER cleaning (step 03):
     - Completeness : share of non-missing values
     - Validity     : values inside the allowed set / range
     - Consistency  : values that agree with each other
     - Uniqueness   : no duplicated encounters

B. Quality RULES (pandera schema): the cleaned table must pass every rule.
   If a rule fails the script stops with an error, so bad data cannot reach
   the analysis.

Reads : data/cleaned/encounters_decoded.parquet, data/cleaned/encounters_clean.parquet
Writes: docs/quality/quality_metrics.csv   (dimension, check, before, after)
        docs/quality/completeness.csv      (% missing per column, before vs after)
        docs/quality/quality_report.md

Run   : python pipeline/04_quality.py
"""
import pandas as pd
import pandera.pandas as pa

from common import (AGE_BANDS, CLEAN_FILE, DECODED_FILE, EXCLUDED_DISCHARGE_IDS,
                    MEDICATION_COLUMNS, QUALITY_DIR)

VALID_A1C = {"None", "Not measured", "Norm", ">7", ">8"}
VALID_GLUCOSE = {"None", "Not measured", "Norm", ">200", ">300"}
VALID_DRUG_STATUS = {"No", "Steady", "Up", "Down"}


# ---------------------------------------------------------------------------
# A. Quality metrics — each function returns a % of rows that PASS the check
# ---------------------------------------------------------------------------
def pct(mask: pd.Series) -> float:
    """Share of True values, in percent."""
    return round(100 * mask.mean(), 2)


def quality_checks(df: pd.DataFrame) -> list[dict]:
    """Compute every quality check on one version of the table."""
    drugs = [c for c in MEDICATION_COLUMNS if c in df.columns]
    analysis_columns = [c for c in df.columns if not c.startswith("class_")]

    checks = [
        # --- Completeness: cells that are filled in -----------------------
        ("Completeness", "All cells filled (analysis columns)",
         round(100 * df[analysis_columns].notna().to_numpy().mean(), 2)),
        ("Completeness", "race filled", pct(df["race"].notna())),
        ("Completeness", "payer_code filled", pct(df["payer_code"].notna())),
        ("Completeness", "medical_specialty filled", pct(df["medical_specialty"].notna())),
        ("Completeness", "weight filled (column dropped after)",
         pct(df["weight"].notna()) if "weight" in df else None),
        ("Completeness", "Known discharge destination", pct(df["discharge_disposition"] != "Unknown")),

        # --- Validity: value is in the allowed set / range ------------------
        ("Validity", "gender is Female/Male", pct(df["gender"].isin(["Female", "Male"]))),
        ("Validity", "age is a valid band", pct(df["age"].astype(str).isin(AGE_BANDS))),
        ("Validity", "time_in_hospital within 1-14 days", pct(df["time_in_hospital"].between(1, 14))),
        ("Validity", "A1Cresult in allowed set", pct(df["A1Cresult"].isin(VALID_A1C))),
        ("Validity", "max_glu_serum in allowed set", pct(df["max_glu_serum"].isin(VALID_GLUCOSE))),
        ("Validity", "drug columns in {No, Steady, Up, Down}",
         pct(df[drugs].isin(VALID_DRUG_STATUS).all(axis=1))),
        ("Validity", "patient alive, not in hospice (can be readmitted)",
         pct(~df["discharge_disposition_id"].isin(EXCLUDED_DISCHARGE_IDS))),

        # --- Consistency: fields that should agree -------------------------
        ("Consistency", "diabetesMed=No only if no diabetes drug given",
         pct(~((df["diabetesMed"] == "No") & (df["n_diabetes_drugs"] > 0)))),
        ("Consistency", "change=Ch only if a drug dose changed or started",
         pct(~((df["change"] == "Ch") & (df["n_diabetes_drugs"] == 0)))),
        ("Consistency", "same gender for every encounter of a patient",
         pct(df.groupby("patient_nbr")["gender"].transform("nunique") == 1)),
        ("Consistency", "same race for every encounter of a patient",
         pct(df.groupby("patient_nbr")["race"].transform("nunique") <= 1)),

        # --- Uniqueness ----------------------------------------------------
        ("Uniqueness", "encounter_id is unique", pct(~df["encounter_id"].duplicated())),
        ("Uniqueness", "no fully duplicated rows", pct(~df.duplicated())),
    ]
    return [{"dimension": d, "check": c, "value_pct": v} for d, c, v in checks]


# ---------------------------------------------------------------------------
# B. Quality rules on the CLEANED table (pandera)
# ---------------------------------------------------------------------------
clean_schema = pa.DataFrameSchema(
    {
        "encounter_id": pa.Column(int, unique=True),
        "patient_nbr": pa.Column(int),
        "gender": pa.Column(str, pa.Check.isin(["Female", "Male"])),
        "age": pa.Column("category", pa.Check(lambda s: s.astype(str).isin(AGE_BANDS))),
        "discharge_disposition_id": pa.Column(
            int, pa.Check.notin(EXCLUDED_DISCHARGE_IDS),
            description="no deceased / hospice patients"),
        "time_in_hospital": pa.Column(int, pa.Check.in_range(1, 14)),
        "num_lab_procedures": pa.Column(int, pa.Check.ge(0)),
        "num_medications": pa.Column(int, pa.Check.ge(0)),
        "number_diagnoses": pa.Column(int, pa.Check.in_range(1, 16)),
        "A1Cresult": pa.Column(str, pa.Check.isin(["Not measured", "Norm", ">7", ">8"])),
        "max_glu_serum": pa.Column(str, pa.Check.isin(["Not measured", "Norm", ">200", ">300"])),
        "readmitted": pa.Column(str, pa.Check.isin(["NO", "<30", ">30"])),
        "readmit_30": pa.Column("int8", pa.Check.isin([0, 1])),
        "race": pa.Column(str, nullable=True),            # missing allowed (handled in step 06)
        "payer_code": pa.Column(str, nullable=True),
        "medical_specialty": pa.Column(str, nullable=True),
        "diag_1_group": pa.Column(str, nullable=True),
    },
    checks=[
        # weight and constant columns must be gone
        pa.Check(lambda df: "weight" not in df.columns, error="weight not dropped"),
        pa.Check(lambda df: "examide" not in df.columns, error="constant column not dropped"),
        # outcome must agree with the raw label
        pa.Check(lambda df: ((df["readmitted"] == "<30") == (df["readmit_30"] == 1)).all(),
                 error="readmit_30 does not match readmitted"),
    ],
    strict=False,     # other columns are allowed
    coerce=False,
)


def main() -> None:
    before = pd.read_parquet(DECODED_FILE)
    after = pd.read_parquet(CLEAN_FILE)

    # --- A. metrics before vs after -----------------------------------------
    metrics_before = pd.DataFrame(quality_checks(before)).rename(columns={"value_pct": "before_pct"})
    metrics_after = pd.DataFrame(quality_checks(after)).rename(columns={"value_pct": "after_pct"})
    metrics = metrics_before.merge(metrics_after, on=["dimension", "check"])
    metrics.insert(2, "rows_before", len(before))
    metrics.insert(3, "rows_after", len(after))
    metrics.to_csv(QUALITY_DIR / "quality_metrics.csv", index=False)

    # % missing per column, before vs after (used for the missingness chart)
    completeness = pd.DataFrame({
        "pct_missing_before": (100 * before.isna().mean()).round(2),
        "pct_missing_after": (100 * after.isna().mean()).round(2),
    }).rename_axis("column").reset_index()
    completeness = completeness[completeness["pct_missing_before"] > 0]
    completeness.to_csv(QUALITY_DIR / "completeness.csv", index=False)

    # --- B. validate the cleaned table --------------------------------------
    clean_schema.validate(after, lazy=True)     # lazy=True -> report ALL failures at once
    print("pandera: cleaned table passes every quality rule")

    # --- Report ----------------------------------------------------------------
    cleaning_log = pd.read_csv(QUALITY_DIR / "cleaning_log.csv")
    integration_log = pd.read_csv(QUALITY_DIR / "integration_log.csv")
    # astype(object) so a text dash can replace the empty "after" value of weight
    show = metrics.drop(columns=["rows_before", "rows_after"]).astype(object).fillna("—")
    report = [
        "# Data quality report",
        "",
        "Generated by `pipeline/04_quality.py`. *Before* = raw data after typing and decoding "
        f"(step 02, {len(before):,} rows). *After* = cleaned data (step 03, {len(after):,} rows).",
        "",
        "## 1. Integration (joins with reference tables)",
        integration_log.to_markdown(index=False),
        "",
        "ICD-9 codes in none of the Strack et al. (2014) ranges, including V and E codes, are "
        "grouped as *Other*.",
        "",
        "## 2. Cleaning steps",
        cleaning_log.to_markdown(index=False),
        "",
        "## 3. Quality dimensions: % of rows passing each check",
        show.to_markdown(index=False),
        "",
        "## 4. Remaining missing values (handled at analysis time)",
        completeness.to_markdown(index=False),
        "",
        "- `race`, `payer_code` and `medical_specialty` keep their missing values in the cleaned "
        "zone. Step 06 adds a *Missing* category. Pair B compares this with complete-case "
        "analysis and with multiple imputation.",
        "- Codes in `IDS_mapping.csv` such as *NULL*, *Not Mapped* and *Not Available* are decoded "
        "as *Unknown*.",
        "- Consistency checks that fall below 100% are a property of the source EHR, for example "
        "race recorded differently at two visits. These rows are kept and documented, not changed.",
        "",
        "## 5. Automated rules (pandera)",
        "The cleaned table passed every rule: unique `encounter_id`; gender is Female or Male; "
        "no expired or hospice discharge; `time_in_hospital` within 1–14 days; valid categories "
        "for A1Cresult, max_glu_serum and readmitted; `readmit_30` matches `readmitted`; "
        "`weight` and the constant columns are dropped.",
    ]
    (QUALITY_DIR / "quality_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(show.to_string(index=False))
    print(f"Written: {QUALITY_DIR / 'quality_report.md'}")


if __name__ == "__main__":
    main()
