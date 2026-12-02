"""
Groupings of detailed categories into a few readable groups.

Used by the star schema (step 05: dimension attributes for the dashboard) and
by feature engineering (step 06: variables for the statistical models), so
both always use the SAME definitions.

Each function takes a pandas Series and returns a Series of group labels.
The FIRST label of each *_LEVELS list is the reference level in regressions.
"""
import pandas as pd

# ---------------------------------------------------------------------------
# Age: 10 bands -> 4 groups. Reference = 60-80 (the largest group).
# ---------------------------------------------------------------------------
AGE_GROUP_LEVELS = ["60-79", "<40", "40-59", "80+"]
_AGE_BAND_TO_GROUP = {
    "[0-10)": "<40", "[10-20)": "<40", "[20-30)": "<40", "[30-40)": "<40",
    "[40-50)": "40-59", "[50-60)": "40-59",
    "[60-70)": "60-79", "[70-80)": "60-79",
    "[80-90)": "80+", "[90-100)": "80+",
}


def age_group(age_band: pd.Series) -> pd.Series:
    return age_band.astype(str).map(_AGE_BAND_TO_GROUP)


# ---------------------------------------------------------------------------
# Discharge destination (discharge_disposition_id) -> 5 groups. Reference = Home.
# Ids 11, 13, 14, 19, 20, 21 (expired / hospice) are already removed in step 03.
# ---------------------------------------------------------------------------
DISCHARGE_GROUP_LEVELS = ["Home", "Home with health service", "Care facility (SNF/ICF/nursing)",
                          "Other hospital / rehab", "Other / unknown"]
_DISCHARGE_ID_TO_GROUP = {
    1: "Home",
    6: "Home with health service", 8: "Home with health service",
    3: "Care facility (SNF/ICF/nursing)", 4: "Care facility (SNF/ICF/nursing)",
    15: "Care facility (SNF/ICF/nursing)", 24: "Care facility (SNF/ICF/nursing)",
    2: "Other hospital / rehab", 5: "Other hospital / rehab", 9: "Other hospital / rehab",
    10: "Other hospital / rehab", 22: "Other hospital / rehab", 23: "Other hospital / rehab",
    27: "Other hospital / rehab", 28: "Other hospital / rehab", 29: "Other hospital / rehab",
    30: "Other hospital / rehab",
    # 7 = left against medical advice, 12/16/17 = outpatient follow-up, 18/25/26 = unknown
}


def discharge_group(discharge_id: pd.Series) -> pd.Series:
    return discharge_id.map(_DISCHARGE_ID_TO_GROUP).fillna("Other / unknown")


# ---------------------------------------------------------------------------
# Admission source (admission_source_id) -> 4 groups. Reference = Emergency room.
# ---------------------------------------------------------------------------
ADMISSION_SOURCE_LEVELS = ["Emergency room", "Referral", "Transfer", "Other / unknown"]
_ADMISSION_SOURCE_TO_GROUP = {
    7: "Emergency room",
    1: "Referral", 2: "Referral", 3: "Referral",
    4: "Transfer", 5: "Transfer", 6: "Transfer", 10: "Transfer", 18: "Transfer",
    22: "Transfer", 25: "Transfer", 26: "Transfer",
}


def admission_source_group(source_id: pd.Series) -> pd.Series:
    return source_id.map(_ADMISSION_SOURCE_TO_GROUP).fillna("Other / unknown")


# ---------------------------------------------------------------------------
# Admission type (admission_type_id) -> 4 groups. Reference = Emergency.
# ---------------------------------------------------------------------------
ADMISSION_TYPE_LEVELS = ["Emergency", "Urgent", "Elective", "Other / unknown"]
_ADMISSION_TYPE_TO_GROUP = {1: "Emergency", 2: "Urgent", 3: "Elective"}


def admission_type_group(type_id: pd.Series) -> pd.Series:
    return type_id.map(_ADMISSION_TYPE_TO_GROUP).fillna("Other / unknown")


# ---------------------------------------------------------------------------
# Medical specialty of the admitting physician (~70 values) -> 7 groups.
# Similar to Strack et al. (2014). Reference = Internal medicine.
# ---------------------------------------------------------------------------
SPECIALTY_GROUP_LEVELS = ["Internal medicine", "Family/general practice", "Cardiology",
                          "Surgery", "Emergency/trauma", "Other", "Missing"]


def specialty_group(specialty: pd.Series) -> pd.Series:
    def one(value) -> str:
        if pd.isna(value):
            return "Missing"
        if value == "InternalMedicine":
            return "Internal medicine"
        if value == "Family/GeneralPractice":
            return "Family/general practice"
        if value.startswith("Cardiology"):
            return "Cardiology"
        if value.startswith("Surgery") or value.startswith("Surgeon"):
            return "Surgery"
        if value == "Emergency/Trauma":
            return "Emergency/trauma"
        return "Other"
    return specialty.map(one)


# ---------------------------------------------------------------------------
# Primary diagnosis group: the 9 Strack groups. Reference = Circulatory (largest).
# ---------------------------------------------------------------------------
DIAG_GROUP_LEVELS = ["Circulatory", "Respiratory", "Digestive", "Diabetes", "Injury",
                     "Musculoskeletal", "Genitourinary", "Neoplasms", "Other"]


# ---------------------------------------------------------------------------
# HbA1c — the exposure. Four groups as in Strack et al. (2014).
#   Not measured | Below 8% ("Norm" or ">7", i.e. 7-8%) |
#   Above 8%, no medication change | Above 8%, medication changed
# Reference = Not measured.
# ---------------------------------------------------------------------------
HBA1C_GROUP_LEVELS = ["Not measured", "Below 8%", "Above 8%, no med change",
                      "Above 8%, med changed"]


def hba1c_group(a1c_result: pd.Series, med_change: pd.Series) -> pd.Series:
    group = pd.Series("Not measured", index=a1c_result.index, dtype=object)
    group[a1c_result.isin(["Norm", ">7"])] = "Below 8%"
    group[(a1c_result == ">8") & (med_change == "No")] = "Above 8%, no med change"
    group[(a1c_result == ">8") & (med_change == "Ch")] = "Above 8%, med changed"
    return group


# ---------------------------------------------------------------------------
# Race: missing values get their own category. Reference = Caucasian.
# ---------------------------------------------------------------------------
RACE_LEVELS = ["Caucasian", "AfricanAmerican", "Hispanic", "Asian", "Other", "Missing"]


def race_category(race: pd.Series) -> pd.Series:
    return race.fillna("Missing")
