"""
Sections 2 and 3: the data before cleaning (profiling) and after cleaning.

  Figure 1  fig01_missing_raw            missing values, unknown codes, tests not done (raw data)
  Figure 2  fig02_encounters_per_patient patients by number of encounters (raw data)
  Table 1   tab01_raw_summary            raw data summary
  Figure 3  fig03_sample_flow            sample selection (rules that remove encounters)
  Table 2   tab02_cleaning_steps         every cleaning rule, incl. those that keep all rows
  Figure 4  fig04_missing_before_after   % missing before vs after cleaning
  Table 3   tab03_quality_checks         quality checks after cleaning

Reads : data/raw/diabetic_data.csv, data/raw/IDS_mapping.csv,
        data/cleaned/encounters_clean.parquet,
        docs/quality/{profile_columns,cleaning_log,completeness,quality_metrics,integration_log}.csv
"""
import importlib

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

from vizkit import (BLUE, GREY, INK, LIGHT, MUTED, ORANGE, Entry, check, fmt_int, fmt_num, fmt_pct,
                    footer, register, save_data, save_figure, save_table)
from common import (CLEAN_FILE, EXCLUDED_DISCHARGE_IDS, MISSING_MARKER, QUALITY_DIR,
                    RAW_DATA_FILE, read_ids_mapping)

# "NULL", "Not Mapped", ... : the same set step 02 decodes to "Unknown"
UNKNOWN_LABELS = importlib.import_module("02_integrate").UNKNOWN_LABELS

KIND_MISSING = "Missing value (marked '?')"
KIND_UNKNOWN = "Administrative 'unknown' code"
KIND_NOT_DONE = "Test not done (value 'None')"

DESCRIPTION = {
    "weight": "body weight", "medical_specialty": "admitting specialty",
    "payer_code": "payer", "diag_1": "primary diagnosis",
    "diag_2": "secondary diagnosis 1", "diag_3": "secondary diagnosis 2",
    "admission_type_id": "admission type", "admission_source_id": "admission source",
    "discharge_disposition_id": "discharge destination", "gender": "sex",
    "A1Cresult": "HbA1c", "max_glu_serum": "max serum glucose",
}


def label(column: str) -> str:
    description = DESCRIPTION.get(column, column)
    return column if description == column else f"{column} ({description})"


def pct_text(n: int, total: int) -> str:
    share = n / total
    if 0 < share < 0.0001:
        return "<0.01%"
    return fmt_pct(share, 2 if share < 0.01 else 1)


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = pd.read_csv(RAW_DATA_FILE, dtype=str, keep_default_na=False)   # as step 01
    clean = pd.read_parquet(CLEAN_FILE)
    return raw, clean


# =====================================================================================
# Section 2 — before cleaning
# =====================================================================================
def missing_raw(raw: pd.DataFrame) -> pd.DataFrame:
    """Three kinds of 'no value' in the raw file, one row per variable."""
    n = len(raw)
    rows = []
    for column in raw.columns:                                   # '?' = missing
        k = int((raw[column] == MISSING_MARKER).sum())
        if k:
            rows.append((KIND_MISSING, column, k))
    mapping = read_ids_mapping()                                 # administrative 'unknown' codes
    for column, table in mapping.items():
        unknown_ids = table.loc[table["description"].isin(UNKNOWN_LABELS), "id"].astype(str)
        rows.append((KIND_UNKNOWN, column, int(raw[column].isin(unknown_ids).sum())))
    rows.append((KIND_UNKNOWN, "gender", int((raw["gender"] == "Unknown/Invalid").sum())))
    for column in ["A1Cresult", "max_glu_serum"]:                # 'None' = test not done
        rows.append((KIND_NOT_DONE, column, int((raw[column] == "None").sum())))
    out = pd.DataFrame(rows, columns=["kind", "column", "n"])
    out["denominator"] = n
    out["pct"] = 100 * out["n"] / n
    return out


def fig_missing_raw(raw: pd.DataFrame) -> None:
    table = missing_raw(raw)
    n = len(raw)

    # check against the profiling output of step 01
    profile = pd.read_csv(QUALITY_DIR / "profile_columns.csv").set_index("column")
    q = table[table["kind"] == KIND_MISSING]
    check("Figure 1: '?' counts match docs/quality/profile_columns.csv",
          (q.set_index("column")["n"] == profile.loc[q["column"], "n_missing"]).all(),
          f"{len(q)} variables contain '?'")

    kinds = [KIND_MISSING, KIND_UNKNOWN, KIND_NOT_DONE]
    colors = {KIND_MISSING: BLUE, KIND_UNKNOWN: ORANGE, KIND_NOT_DONE: GREY}
    sizes = [int((table["kind"] == k).sum()) for k in kinds]
    fig, axes = plt.subplots(len(kinds), 1, figsize=(7.2, 0.33 * sum(sizes) + 2.2),
                             gridspec_kw={"height_ratios": sizes, "hspace": 0.75}, sharex=True)
    for ax, kind in zip(axes, kinds):
        part = table[table["kind"] == kind].sort_values("pct")
        y = np.arange(len(part))
        ax.barh(y, part["pct"], color=colors[kind], height=0.62)
        ax.set_yticks(y, [label(c) for c in part["column"]])
        for yi, (k, p) in enumerate(zip(part["n"], part["pct"])):
            ax.text(p + 1, yi, f"{pct_text(k, n)}  ({fmt_int(k)} encounters)", va="center", fontsize=8)
        ax.set_title(kind, fontsize=9.5)
        ax.set_xlim(0, 120)
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="x", color=LIGHT, linewidth=0.6)
        ax.set_axisbelow(True)
    axes[-1].set_xticks(range(0, 101, 20), [f"{v}%" for v in range(0, 101, 20)])
    axes[-1].set_xlabel(f"Share of all encounters (denominator: {fmt_int(n)} encounters, raw data)")
    fig.suptitle("Figure 1. Missing values, 'unknown' codes and tests not done in the raw data",
                 x=0.0, ha="left", fontsize=11, fontweight="bold", y=1.0)
    footer(fig, "'Unknown' code = description NULL / Not Mapped / Not Available / Unknown/Invalid in "
                "IDS_mapping.csv (decoded to 'Unknown' in step 02). 'None' in HbA1c and glucose means the "
                "test was not done; it is not missing data.\nSource: data/raw/diabetic_data.csv, conventions "
                "of pipeline/01_profile.py.")
    files = save_figure(fig, "fig01_missing_raw")
    files.append(save_data(table, "fig01_missing_raw_data"))
    register(Entry(
        "Figure 1", "Missing values, 'unknown' codes and tests not done, by variable (raw data)", files,
        "data/raw/diabetic_data.csv, IDS_mapping.csv", f"{fmt_int(n)} encounters (raw data)",
        "Data team (Pair A), lecturer", "Which variables are missing most, and what kind of 'missing' is it?",
        "Drop weight; keep a 'Missing' level for payer_code and medical_specialty; keep 'Not measured' as "
        "its own group", "Main report", "2. Before cleaning",
        "weight is 96.9% missing and is dropped. Administrative 'unknown' codes and 'None' for lab tests "
        "carry meaning and are handled differently from '?'."))


def fig_encounters_per_patient(raw: pd.DataFrame) -> None:
    visits = raw.groupby("patient_nbr").size()
    groups = pd.cut(visits, [0, 1, 2, 3, np.inf], labels=["1", "2", "3", "≥4"])
    table = groups.value_counts().sort_index().rename("patients").reset_index()
    table.columns = ["encounters_per_patient", "patients"]
    n_patients = len(visits)
    table["pct"] = 100 * table["patients"] / n_patients
    share_multi = int(visits[visits > 1].sum()) / len(raw)
    check("Figure 2: patients across groups = unique patient_nbr", table["patients"].sum() == n_patients,
          f"{fmt_int(n_patients)} patients")

    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    x = np.arange(len(table))
    ax.bar(x, table["patients"], color=[GREY] + [BLUE] * 3, width=0.6)
    for xi, (k, p) in enumerate(zip(table["patients"], table["pct"])):
        ax.text(xi, k + n_patients * 0.012, f"{fmt_int(k)}\n({fmt_num(p, 1)}%)", ha="center",
                va="bottom", fontsize=8.5)
    ax.set_xticks(x, table["encounters_per_patient"])
    ax.set_ylim(0, table["patients"].max() * 1.18)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: fmt_int(v)))
    ax.set_ylabel("Patients")
    ax.set_xlabel("Encounters per patient in the data")
    ax.grid(axis="y", color=LIGHT, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_title("Figure 2. Encounters per patient", pad=22)
    ax.text(0, 1.02, f"{fmt_int(n_patients - table['patients'].iloc[0])} patients have ≥2 encounters; "
            f"these encounters are {fmt_pct(share_multi)} of all encounters", transform=ax.transAxes,
            fontsize=8.5, color=MUTED)
    footer(fig, f"Denominator: {fmt_int(n_patients)} patients (patient_nbr) with {fmt_int(len(raw))} encounters, "
                "raw data. Encounters of the same patient are not independent, so the models use "
                "cluster-robust standard errors by patient_nbr.")
    files = save_figure(fig, "fig02_encounters_per_patient")
    files.append(save_data(table, "fig02_encounters_per_patient_data"))
    register(Entry(
        "Figure 2", "Encounters per patient", files, "data/raw/diabetic_data.csv",
        f"{fmt_int(n_patients)} patients",
        "Statistics team (Pair B), lecturer", "Are encounters repeated within patients, and how much?",
        "Use cluster-robust standard errors by patient_nbr for the 95% CIs of the ORs",
        "Main report", "2. Before cleaning",
        f"{fmt_pct(share_multi)} of encounters belong to patients with 2 or more encounters. Encounters of "
        "the same patient tend to be alike, so treating them as independent would make the CIs too "
        "narrow; the models therefore cluster standard errors by patient_nbr."))


def table_raw_summary(raw: pd.DataFrame) -> None:
    n = len(raw)
    rows = [
        ("Encounters (rows)", n, "encounters", "—"),
        ("Unique patients (patient_nbr)", raw["patient_nbr"].nunique(), "patients", "—"),
        ("Columns", raw.shape[1], "columns", "—"),
        ("Duplicated encounter_id", int(raw["encounter_id"].duplicated().sum()), "encounters",
         f"of {fmt_int(n)} encounters"),
        ("Fully duplicated rows", int(raw.duplicated().sum()), "rows", f"of {fmt_int(n)} rows"),
    ]
    for value, text in [("<30", "readmitted within 30 days"), (">30", "readmitted after 30 days"),
                        ("NO", "not readmitted")]:
        k = int((raw["readmitted"] == value).sum())
        rows.append((f"readmitted = \"{value}\" ({text})", k, "encounters",
                     f"{fmt_pct(k / n, 2)} of {fmt_int(n)} encounters"))
    numbers = pd.DataFrame(rows, columns=["item", "value", "unit", "denominator"])
    check("Table 1: readmitted labels add up to all encounters", numbers["value"].iloc[-3:].sum() == n,
          fmt_int(n))
    profile = pd.read_csv(QUALITY_DIR / "profile_columns.csv")
    check("Table 1: patient count matches the profile (step 01)",
          numbers["value"].iloc[1] == profile.set_index("column").loc["patient_nbr", "n_unique"],
          fmt_int(numbers["value"].iloc[1]))
    formatted = pd.DataFrame({"Item": numbers["item"], "Value": numbers["value"].map(fmt_int),
                              "Unit": numbers["unit"], "Share / denominator": numbers["denominator"]})
    files = save_table(numbers, formatted, "tab01_raw_summary", "Table 1. Raw data summary",
                       "Source: data/raw/diabetic_data.csv (UCI Diabetes 130-US Hospitals, 1999–2008).",
                       ["---", "---:", "---", "---"])
    register(Entry(
        "Table 1", "Raw data summary", files, "data/raw/diabetic_data.csv", f"{fmt_int(n)} encounters",
        "All readers of the report", "How large is the raw data and how is it structured?",
        "Fix the unit of analysis (encounter) and the outcome (readmitted = \"<30\")",
        "Main report", "2. Before cleaning"))


# =====================================================================================
# Section 3 — after cleaning
# =====================================================================================
RULES = {
    "R1": ("Remove encounters with gender 'Unknown/Invalid'", "Remove encounters"),
    "R2": ("Remove encounters discharged as expired or to hospice", "Remove encounters"),
    "R3": ("Drop column weight (96.9% missing)", "Drop column"),
    "R4": ("Drop constant columns (examide, citoglipton, class_unclassified)", "Drop column"),
    "R5": ("Relabel 'None' as 'Not measured' (A1Cresult, max_glu_serum)", "Relabel"),
    "R6": ("Create outcome readmit_30 = 1 if readmitted = \"<30\"", "Create variable"),
}
R2_LABELS = {11: "Expired", 13: "Hospice / home", 14: "Hospice / medical facility",
             19: "Expired at home (Medicaid)", 20: "Expired in facility (Medicaid)",
             21: "Expired, place unknown (Medicaid)"}


def cleaning_log() -> pd.DataFrame:
    log = pd.read_csv(QUALITY_DIR / "cleaning_log.csv")
    log["code"] = log["rule"].str.split().str[0]
    return log


def fig_sample_flow(raw: pd.DataFrame, clean: pd.DataFrame) -> None:
    log = cleaning_log()
    removing = log[log["rows_removed"] > 0]
    start, end = int(log["rows_before"].iloc[0]), int(log["rows_after"].iloc[-1])
    check("Figure 3: log input = rows in the raw data", start == len(raw), fmt_int(start))
    check("Figure 3: log output = rows in the cleaned file", end == len(clean), fmt_int(end))
    check("Figure 3: input − removed = remaining", start - removing["rows_removed"].sum() == end,
          f"{fmt_int(start)} − {fmt_int(removing['rows_removed'].sum())} = {fmt_int(end)}")
    for code, expected in [("R1", 3), ("R2", 2423)]:
        got = int(log.loc[log["code"] == code, "rows_removed"].iloc[0])
        check(f"Figure 3: {code} matches the reported benchmark ({fmt_int(expected)})", got == expected,
              fmt_int(got))

    # detail of R2: removed encounters per discharge code (after R1)
    mapping = read_ids_mapping()["discharge_disposition_id"].set_index("id")["description"]
    after_r1 = raw[raw["gender"] != "Unknown/Invalid"]
    r2 = after_r1["discharge_disposition_id"].astype(int).value_counts()
    r2 = r2[r2.index.isin(EXCLUDED_DISCHARGE_IDS)].sort_index()
    check("Figure 3: R2 detail by code adds up", r2.sum() == 2423, fmt_int(r2.sum()))

    patients = {"start": raw["patient_nbr"].nunique(), "end": clean["patient_nbr"].nunique()}
    fig, ax = plt.subplots(figsize=(7.2, 5.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")

    def box(x, y, w, h, text, face="white", edge=INK, weight="normal", size=9):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    facecolor=face, edgecolor=edge, linewidth=1))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, weight=weight,
                linespacing=1.4)

    def arrow(x0, y0, x1, y1):
        ax.annotate("", (x1, y1), (x0, y0), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1))

    main_x, main_w, tall = 0.1, 4.2, 1.5
    top, middle, bottom = 8.3, 5.3, 1.4
    box(main_x, top, main_w, tall,
        f"Raw data\n{fmt_int(start)} encounters\n({fmt_int(patients['start'])} patients)", weight="bold")
    r1 = removing.iloc[0]
    box(main_x, middle, main_w, 0.9, f"{fmt_int(int(r1['rows_after']))} encounters remain")
    box(main_x, bottom, main_w, tall,
        f"Analysis sample\n{fmt_int(end)} encounters\n({fmt_int(patients['end'])} patients)",
        face="#E5F1F8", edge=BLUE, weight="bold")
    cx = main_x + main_w / 2
    arrow(cx, top, cx, middle + 0.9)
    arrow(cx, middle, cx, bottom + tall)

    side_x, side_w = 5.0, 4.95
    box(side_x, 6.75, side_w, 1.0, f"Removed {fmt_int(r1['rows_removed'])} encounters (R1)\n"
        "gender 'Unknown/Invalid'", face="#F4F4F4", edge=GREY)
    arrow(cx, 7.25, side_x, 7.25)
    r2_row = removing.iloc[1]
    ax.add_patch(FancyBboxPatch((side_x, 1.4), side_w, 3.4, boxstyle="round,pad=0.02,rounding_size=0.12",
                                facecolor="#F4F4F4", edgecolor=GREY, linewidth=1))
    ax.text(side_x + side_w / 2, 4.5, f"Removed {fmt_int(r2_row['rows_removed'])} encounters (R2)\n"
            "discharged as expired / to hospice\n(cannot be readmitted)", ha="center", va="top",
            fontsize=9, linespacing=1.4)
    for i, (code, k) in enumerate(r2.items()):
        yy = 2.85 - 0.28 * i
        ax.text(side_x + 0.2, yy, f"code {code}  {R2_LABELS.get(code, mapping[code])}", fontsize=7.4,
                color=MUTED, va="center")
        ax.text(side_x + side_w - 0.2, yy, fmt_int(k), fontsize=7.4, color=MUTED, va="center", ha="right")
    arrow(cx, 4.1, side_x, 4.1)
    ax.text(0.1, 0.95, "Rules R3–R6 (drop weight and constant columns, relabel 'None', create "
            "readmit_30)\ndo not change the number of encounters; see Table 2.", fontsize=7.8, color=MUTED,
            va="top")
    ax.set_title("Figure 3. Sample selection", loc="left")
    footer(fig, "Source: docs/quality/cleaning_log.csv (pipeline/03_clean.py); R2 detail counted in "
                "data/raw/diabetic_data.csv after R1.", y=0.02)
    files = save_figure(fig, "fig03_sample_flow")
    register(Entry(
        "Figure 3", "Sample selection", files, "docs/quality/cleaning_log.csv, data/raw/diabetic_data.csv",
        f"{fmt_int(start)} → {fmt_int(end)} encounters",
        "Lecturer, readers of the report", "How was the analysis sample built from the raw data?",
        "Judge whether the exclusion criteria are reasonable", "Main report", "3. After cleaning",
        "3 encounters with unknown gender and 2,423 expired/hospice encounters (cannot be readmitted) "
        "were removed."))


def table_cleaning_steps() -> None:
    log = cleaning_log()
    numbers = log[["code", "rule", "rows_before", "rows_after", "rows_removed", "detail"]]
    formatted = pd.DataFrame({
        "Rule": log["code"],
        "Action": [RULES[c][0] for c in log["code"]],
        "Type": [RULES[c][1] for c in log["code"]],
        "Encounters before": log["rows_before"].map(fmt_int),
        "Encounters removed": [fmt_int(k) if k else "0 (no change)" for k in log["rows_removed"]],
        "Encounters after": log["rows_after"].map(fmt_int),
        "Detail (log)": log["detail"],
    })
    files = save_table(numbers, formatted, "tab02_cleaning_steps", "Table 2. Cleaning steps",
                       "Source: docs/quality/cleaning_log.csv, written by pipeline/03_clean.py.",
                       ["---", "---", "---", "---:", "---:", "---:", "---"])
    register(Entry(
        "Table 2", "Cleaning steps (including steps that keep all encounters)", files,
        "docs/quality/cleaning_log.csv", "Encounters before/after each step",
        "Lecturer, data team", "What did each cleaning rule change?",
        "Check that the process is reproducible", "Main report", "3. After cleaning"))


def fig_missing_before_after(raw: pd.DataFrame, clean: pd.DataFrame) -> None:
    columns = ["weight", "medical_specialty", "payer_code", "race", "diag_3", "diag_2", "diag_1"]
    rows = []
    for c in columns:
        before = int((raw[c] == MISSING_MARKER).sum())
        after = int(clean[c].isna().sum()) if c in clean else None
        rows.append({"column": c, "n_before": before, "denominator_before": len(raw),
                     "pct_before": 100 * before / len(raw),
                     "n_after": after, "denominator_after": len(clean),
                     "pct_after": None if after is None else 100 * after / len(clean)})
    table = pd.DataFrame(rows)
    completeness = pd.read_csv(QUALITY_DIR / "completeness.csv").set_index("column")
    diffs = [abs(r.pct_before - completeness.loc[r.column, "pct_missing_before"]) for r in table.itertuples()]
    check("Figure 4: % missing before cleaning matches docs/quality/completeness.csv", max(diffs) < 0.01,
          f"largest difference {max(diffs):.3f} percentage points")
    kept = table.dropna(subset=["pct_after"])
    diffs = [abs(r.pct_after - completeness.loc[r.column, "pct_missing_after"]) for r in kept.itertuples()]
    check("Figure 4: % missing after cleaning matches docs/quality/completeness.csv", max(diffs) < 0.01,
          f"largest difference {max(diffs):.3f} percentage points")

    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    y = np.arange(len(table))[::-1]
    for yi, r in zip(y, table.itertuples()):
        ax.plot([0, 100], [yi, yi], color=LIGHT, lw=0.6, zorder=0)
        ax.scatter(r.pct_before, yi, s=46, facecolor="white", edgecolor=GREY, linewidth=1.4, zorder=3)
        if r.pct_after is None or pd.isna(r.pct_after):
            ax.text(103, yi, f"{fmt_num(r.pct_before, 1)}% → column dropped", va="center", fontsize=8,
                    color=INK, weight="bold")
        else:
            ax.plot([r.pct_before, r.pct_after], [yi, yi], color=GREY, lw=1.2, zorder=2)
            ax.scatter(r.pct_after, yi, s=30, color=BLUE, zorder=4)
            digits = 2 if r.pct_before < 1 else 1
            ax.text(103, yi, f"{fmt_num(r.pct_before, digits)}% → {fmt_num(r.pct_after, digits)}%",
                    va="center", fontsize=8)
    ax.set_yticks(y, [label(c) for c in table["column"]])
    ax.set_xlim(-2, 140)
    ax.set_xticks(range(0, 101, 20), [f"{v}%" for v in range(0, 101, 20)])
    ax.spines["bottom"].set_bounds(0, 100)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Share of encounters with a missing value ('?')")
    ax.scatter([], [], s=46, facecolor="white", edgecolor=GREY, linewidth=1.4,
               label=f"Before cleaning (n = {fmt_int(len(raw))} encounters)")
    ax.scatter([], [], s=30, color=BLUE, label=f"After cleaning (n = {fmt_int(len(clean))} encounters)")
    ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=2, frameon=False, fontsize=8,
              borderaxespad=0.2)
    ax.set_title("Figure 4. Missing values before and after cleaning", pad=24)
    footer(fig, "Cleaning only removes encounters (R1, R2) and a column (weight); it does not fill in missing "
                "values, so the other variables barely change.\nrace, payer_code and medical_specialty get a "
                "'Missing' level in the curated table; a missing diag_1 is grouped as 'Other'. Source: "
                "data/raw/diabetic_data.csv, data/cleaned/encounters_clean.parquet.")
    files = save_figure(fig, "fig04_missing_before_after")
    files.append(save_data(table, "fig04_missing_before_after_data"))
    register(Entry(
        "Figure 4", "Missing values before and after cleaning", files,
        "data/raw/diabetic_data.csv, data/cleaned/encounters_clean.parquet",
        f"{fmt_int(len(raw))} encounters (before) and {fmt_int(len(clean))} encounters (after)",
        "Data team, statistics team", "How far did cleaning resolve missing values?",
        "Which variables need a 'Missing' level or a sensitivity analysis", "Appendix", "3. After cleaning",
        "weight is dropped; the other variables barely change because cleaning does not impute."))


def table_quality_checks(clean: pd.DataFrame) -> None:
    n = len(clean)
    metrics = pd.read_csv(QUALITY_DIR / "quality_metrics.csv")
    integration = pd.read_csv(QUALITY_DIR / "integration_log.csv")
    rows = []

    def add(group, item, value, denominator, comment=""):
        rows.append({"group": group, "check": item, "result": value, "denominator": denominator,
                     "note": comment})

    unique = clean["encounter_id"].is_unique
    add("Uniqueness", "encounter_id is unique", "Pass" if unique else "Fail",
        f"{fmt_int(n)} encounters", f"{fmt_int(clean['encounter_id'].nunique())} distinct ids")
    for r in metrics[metrics["dimension"] == "Validity"].itertuples():
        add("Validity", r.check, f"{fmt_num(r.after_pct, 2)}%", f"{fmt_int(r.rows_after)} encounters",
            "docs/quality/quality_metrics.csv")
    agree = ((clean["readmitted"] == "<30") == (clean["readmit_30"] == 1)).mean()
    events = int(clean["readmit_30"].sum())
    add("Outcome", "readmit_30 is 0/1 and agrees with readmitted = \"<30\"", f"{fmt_num(100 * agree, 2)}%",
        f"{fmt_int(n)} encounters", f"{fmt_int(events)} encounters with readmit_30 = 1 ({fmt_pct(events / n, 2)})")
    handling = {"diag_1": "grouped as 'Other' in diag_group (curated table)",
                "diag_2": "left empty in diag_2_group", "diag_3": "left empty in diag_3_group"}
    for c in ["medical_specialty", "payer_code", "race", "diag_3", "diag_2", "diag_1"]:
        k = int(clean[c].isna().sum())
        add("Remaining missing values", c, f"{fmt_pct(k / n, 2)} ({fmt_int(k)} encounters)",
            f"{fmt_int(n)} encounters",
            handling.get(c, "'Missing' level in the curated table (race_cat / payer_cat / specialty_group)"))
    for id_col, name in [("admission_type_id", "admission_type"),
                         ("admission_source_id", "admission_source"),
                         ("discharge_disposition_id", "discharge_disposition")]:
        log = integration[integration["join"] == f"IDS_mapping: {id_col}"].iloc[0]
        known = (clean[name] != "Unknown").mean()
        add("Code lookup", f"{id_col} → IDS_mapping.csv",
            f"code matched: {fmt_num(log.pct_matched, 1)}%; true value known: {fmt_num(100 * known, 1)}%",
            f"matched: {fmt_int(log.rows)} raw encounters; known: {fmt_int(n)} encounters",
            "a matched code whose description is NULL / Not Mapped / Not Available / Unknown/Invalid "
            "does not give the true value")
    for r in integration[integration["join"].str.startswith("ICD-9")].itertuples():
        add("Code lookup", r.join.replace("ICD-9 groups: ", "") + " → Strack disease group",
            f"in a specific group: {fmt_num(r.pct_matched, 1)}%", f"{fmt_int(r.rows)} raw encounters with a code",
            "codes outside the ranges (incl. V/E codes) are grouped as 'Other'")
    numbers = pd.DataFrame(rows)
    formatted = numbers.rename(columns={"group": "Dimension", "check": "Check", "result": "Result",
                                        "denominator": "Denominator", "note": "Note"})
    files = save_table(numbers, formatted, "tab03_quality_checks", "Table 3. Data quality checks after cleaning",
                       "Source: data/cleaned/encounters_clean.parquet; docs/quality/quality_metrics.csv and "
                       "integration_log.csv (pipeline/02_integrate.py, 04_quality.py). The pandera rules of "
                       "step 04 must all pass before the pipeline continues.")
    check("Table 3: encounter_id unique after cleaning", unique, fmt_int(n))
    check("Table 3: readmit_30 agrees with readmitted", agree == 1.0, f"{fmt_num(100 * agree, 2)}%")
    register(Entry(
        "Table 3", "Data quality checks after cleaning", files,
        "data/cleaned/encounters_clean.parquet, docs/quality/*.csv", f"{fmt_int(n)} encounters (after cleaning)",
        "Data team, lecturer", "Does the cleaned data pass the quality rules?",
        "Accept the data for analysis; know the remaining limitations", "Main report", "3. After cleaning"))


def run() -> None:
    raw, clean = load()
    print("Section 2 — before cleaning")
    fig_missing_raw(raw)
    fig_encounters_per_patient(raw)
    table_raw_summary(raw)
    print("Section 3 — after cleaning")
    fig_sample_flow(raw, clean)
    table_cleaning_steps()
    fig_missing_before_after(raw, clean)
    table_quality_checks(clean)
