"""
Step 06 — Feature engineering: build the analysis-ready table (Pair A -> Pair B).

Starts from the cleaned encounters and adds the variables the statistical
models need. Categorical variables are stored as pandas Categoricals with the
REFERENCE level first, so regression formulas pick the right baseline.

Reads : data/cleaned/encounters_clean.parquet
Writes: data/curated/encounters.parquet   (one row per encounter)
        docs/data_dictionary.md

Run   : python pipeline/06_features.py
"""
import pandas as pd

import groupings as g
from common import CLEAN_FILE, CURATED_FILE, DOCS_DIR, make_output_folders

# ---------------------------------------------------------------------------
# Data dictionary: description of every column in the curated table.
# (kept next to the code that creates the columns, so they stay in sync)
# ---------------------------------------------------------------------------
DESCRIPTIONS = {
    # identifiers
    "encounter_id": "Unique id of the hospital encounter (primary key).",
    "patient_nbr": "Patient id; a patient can have several encounters (correlated data).",
    "visit_index": "1 for the patient's first encounter in the data, 2 for the second, ... "
                   "(ordered by encounter_id, assumed to follow time).",
    "is_first_encounter": "1 if visit_index == 1. The first-encounter subset has one row per patient.",
    "n_patient_encounters": "Number of encounters of this patient in the cleaned data.",
    # outcome
    "readmit_30": "OUTCOME. 1 = readmitted within 30 days of discharge, 0 = later or never.",
    "readmitted": "Raw label: '<30', '>30' or 'NO'.",
    # exposures
    "hba1c_tested": "EXPOSURE. 1 = HbA1c was measured during the stay (A1Cresult not 'Not measured').",
    "hba1c_group": "HbA1c in 4 groups as in Strack et al. (2014): Not measured / Below 8% / "
                   "Above 8% no med change / Above 8% med changed.",
    "A1Cresult": "Raw HbA1c result: Not measured, Norm (<7%), >7 (7-8%), >8.",
    "glucose_tested": "1 = max glucose serum test was done.",
    "max_glu_serum": "Raw glucose result: Not measured, Norm, >200, >300.",
    "med_change": "TREATMENT. 1 = diabetes medication changed (dose or drug) during the stay.",
    "diabetes_med": "1 = any diabetes medication prescribed.",
    "n_diabetes_drugs": "Number of the 21 diabetes drugs given (value other than 'No').",
    "n_drugs_dose_changed": "Number of diabetes drugs whose dose went Up or Down.",
    "on_insulin": "1 = insulin given.",
    # demographics
    "age": "Age band, 10-year bands (raw).",
    "age_group": "Age in 4 groups: <40, 40-59, 60-79 (reference), 80+.",
    "gender": "Female / Male.",
    "race": "Race as recorded; missing kept as missing (for the missing-data analysis).",
    "race_cat": "Race with a 'Missing' category (reference: Caucasian).",
    "payer_code": "Insurance payer; missing kept as missing (~40%).",
    "payer_cat": "Payer with a 'Missing' category.",
    # admission / discharge
    "admission_type_group": "Emergency (reference) / Urgent / Elective / Other-unknown.",
    "admission_source_group": "Emergency room (reference) / Referral / Transfer / Other-unknown.",
    "discharge_group": "Home (reference) / Home with health service / Care facility / "
                       "Other hospital-rehab / Other-unknown.",
    "admission_type": "Decoded admission type (IDS_mapping.csv).",
    "admission_source": "Decoded admission source (IDS_mapping.csv).",
    "discharge_disposition": "Decoded discharge disposition (IDS_mapping.csv).",
    "medical_specialty": "Specialty of the admitting physician; missing kept as missing (~49%).",
    "specialty_group": "Specialty in 7 groups incl. 'Missing' (reference: Internal medicine).",
    # diagnoses
    "diag_group": "Primary diagnosis (diag_1) in 9 Strack groups (reference: Circulatory).",
    "diag_2_group": "Secondary diagnosis group.",
    "diag_3_group": "Additional secondary diagnosis group.",
    "diabetes_any_diag": "1 = a diabetes code (250.xx) appears in any of the 3 diagnoses.",
    "number_diagnoses": "Number of diagnoses entered in the system.",
    # utilisation during the stay
    "time_in_hospital": "Length of stay in days (1-14).",
    "num_lab_procedures": "Number of lab tests during the stay.",
    "num_procedures": "Number of (non-lab) procedures during the stay.",
    "num_medications": "Number of distinct medications given during the stay.",
    # prior utilisation (the year before the encounter)
    "number_outpatient": "Outpatient visits in the year before.",
    "number_emergency": "Emergency visits in the year before.",
    "number_inpatient": "Inpatient admissions in the year before.",
    "prior_visits": "Total prior visits = outpatient + emergency + inpatient.",
    "any_prior_inpatient": "1 = at least one inpatient admission in the year before.",
}


def as_category(series: pd.Series, levels: list[str]) -> pd.Categorical:
    """Turn a text column into a Categorical whose FIRST level is the reference."""
    unexpected = set(series.dropna().unique()) - set(levels)
    assert not unexpected, f"values not in the level list: {unexpected}"
    return pd.Categorical(series, categories=levels)


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)

    # --- identifiers & repeated encounters --------------------------------------
    out["encounter_id"] = df["encounter_id"]
    out["patient_nbr"] = df["patient_nbr"]
    # encounter_id increases over time in the source, so ranking within a patient
    # gives the visit order (the same assumption as Strack et al.)
    out["visit_index"] = df.groupby("patient_nbr")["encounter_id"].rank(method="first").astype(int)
    out["is_first_encounter"] = (out["visit_index"] == 1).astype("int8")
    out["n_patient_encounters"] = df.groupby("patient_nbr")["encounter_id"].transform("size")

    # --- outcome ---------------------------------------------------------------
    out["readmit_30"] = df["readmit_30"]
    out["readmitted"] = df["readmitted"]

    # --- exposure / treatment --------------------------------------------------
    out["hba1c_tested"] = (df["A1Cresult"] != "Not measured").astype("int8")
    out["hba1c_group"] = as_category(g.hba1c_group(df["A1Cresult"], df["change"]),
                                     g.HBA1C_GROUP_LEVELS)
    out["A1Cresult"] = df["A1Cresult"]
    out["glucose_tested"] = (df["max_glu_serum"] != "Not measured").astype("int8")
    out["max_glu_serum"] = df["max_glu_serum"]
    out["med_change"] = (df["change"] == "Ch").astype("int8")
    out["diabetes_med"] = (df["diabetesMed"] == "Yes").astype("int8")
    out["n_diabetes_drugs"] = df["n_diabetes_drugs"]
    out["n_drugs_dose_changed"] = df["n_drugs_dose_changed"]
    out["on_insulin"] = (df["insulin"] != "No").astype("int8")

    # --- demographics ------------------------------------------------------------
    out["age"] = df["age"]
    out["age_group"] = as_category(g.age_group(df["age"]), g.AGE_GROUP_LEVELS)
    out["gender"] = as_category(df["gender"], ["Female", "Male"])
    out["race"] = df["race"]                                   # keeps missing values
    out["race_cat"] = as_category(g.race_category(df["race"]), g.RACE_LEVELS)
    out["payer_code"] = df["payer_code"]                       # keeps missing values
    payer_levels = ["MC"] + sorted(set(df["payer_code"].dropna()) - {"MC"}) + ["Missing"]
    out["payer_cat"] = as_category(df["payer_code"].fillna("Missing"), payer_levels)

    # --- admission / discharge ----------------------------------------------------
    out["admission_type"] = df["admission_type"]
    out["admission_source"] = df["admission_source"]
    out["discharge_disposition"] = df["discharge_disposition"]
    out["admission_type_group"] = as_category(g.admission_type_group(df["admission_type_id"]),
                                              g.ADMISSION_TYPE_LEVELS)
    out["admission_source_group"] = as_category(g.admission_source_group(df["admission_source_id"]),
                                                g.ADMISSION_SOURCE_LEVELS)
    out["discharge_group"] = as_category(g.discharge_group(df["discharge_disposition_id"]),
                                         g.DISCHARGE_GROUP_LEVELS)
    out["medical_specialty"] = df["medical_specialty"]         # keeps missing values
    out["specialty_group"] = as_category(g.specialty_group(df["medical_specialty"]),
                                         g.SPECIALTY_GROUP_LEVELS)

    # --- diagnoses -----------------------------------------------------------------
    # The 21 encounters without a primary diagnosis code are put in "Other".
    out["diag_group"] = as_category(df["diag_1_group"].fillna("Other"), g.DIAG_GROUP_LEVELS)
    out["diag_2_group"] = df["diag_2_group"]
    out["diag_3_group"] = df["diag_3_group"]
    out["diabetes_any_diag"] = (df[["diag_1_group", "diag_2_group", "diag_3_group"]]
                                == "Diabetes").any(axis=1).astype("int8")
    out["number_diagnoses"] = df["number_diagnoses"]

    # --- utilisation -----------------------------------------------------------------
    for column in ["time_in_hospital", "num_lab_procedures", "num_procedures", "num_medications",
                   "number_outpatient", "number_emergency", "number_inpatient"]:
        out[column] = df[column]
    out["prior_visits"] = df["number_outpatient"] + df["number_emergency"] + df["number_inpatient"]
    out["any_prior_inpatient"] = (df["number_inpatient"] > 0).astype("int8")
    return out


def write_data_dictionary(curated: pd.DataFrame) -> None:
    rows = []
    for column in curated.columns:
        values = curated[column]
        if isinstance(values.dtype, pd.CategoricalDtype):
            example = " / ".join(map(str, values.cat.categories[:6]))
            kind = "category"
        elif pd.api.types.is_numeric_dtype(values):
            example = f"min {values.min()}, median {values.median():g}, max {values.max()}"
            kind = "number"
        else:
            example = " / ".join(map(str, values.dropna().unique()[:4]))
            kind = "text"
        rows.append(f"| `{column}` | {kind} | {100 * values.isna().mean():.1f}% | "
                    f"{DESCRIPTIONS[column]} | {example} |")

    text = [
        "# Data dictionary: `data/curated/encounters.parquet`",
        "",
        "Generated by `pipeline/06_features.py`. One row per hospital encounter "
        f"({len(curated):,} rows, {curated['patient_nbr'].nunique():,} patients).",
        "",
        "Cleaning applied before this step (see `docs/quality/quality_report.md`): expired and "
        "hospice discharges removed, gender Unknown/Invalid removed, `weight` and constant drug "
        "columns dropped, `None` in A1Cresult and max_glu_serum labelled *Not measured*.",
        "",
        "For categorical columns, the **first level listed is the reference** level in regressions.",
        "",
        "| Column | Type | Missing | Description | Values / range |",
        "|---|---|---:|---|---|",
        *rows,
        "",
        "## Star schema (`data/warehouse.duckdb`)",
        "See `docs/star_schema.md` for the diagram and `pipeline/sql/star_schema.sql` for the DDL.",
    ]
    (DOCS_DIR / "data_dictionary.md").write_text("\n".join(text) + "\n", encoding="utf-8")


def main() -> None:
    make_output_folders()
    df = pd.read_parquet(CLEAN_FILE)
    curated = build_features(df)
    curated.to_parquet(CURATED_FILE, index=False)
    write_data_dictionary(curated)

    first = curated[curated["is_first_encounter"] == 1]
    print(f"Curated table: {len(curated):,} encounters, {curated.shape[1]} columns")
    print(f"  first-encounter subset: {len(first):,} patients")
    print(f"  readmit_30 rate: all {curated['readmit_30'].mean():.2%}, "
          f"first encounters {first['readmit_30'].mean():.2%}")
    print(f"  HbA1c tested: {curated['hba1c_tested'].mean():.2%}")
    print(f"Written: {CURATED_FILE}, {DOCS_DIR / 'data_dictionary.md'}")


if __name__ == "__main__":
    main()
