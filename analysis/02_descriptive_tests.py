"""
Analysis 02 — Descriptive statistics and statistical tests (keyword: "statistical tests").

  1. Table 1: patient characteristics by readmission status
     (categorical: n (%) + chi-square; numeric: median [IQR] + Mann-Whitney).
  2. Chi-square tests: readmission <30d vs HbA1c tested, and vs medication change.
     Effect sizes: risk difference (95% CI), odds ratio (95% CI), Cramer's V.
  3. Mann-Whitney tests: length of stay and number of lab tests by readmission.
     Effect size: rank-biserial correlation.
  4. Readmission rate (95% Wilson CI) by primary diagnosis x HbA1c tested
     -> data for chart 2.

Sample: first encounter per patient.
Writes: results/table1.csv, results/tests.csv,
        results/readmit_rate_by_diag_hba1c.csv, results/readmit_rate_by_hba1c_group.csv
"""
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.contingency_tables import Table2x2

from helpers import load_curated, save_result, wilson_ci

CATEGORICAL = ["age_group", "gender", "race_cat", "admission_type_group",
               "admission_source_group", "discharge_group", "specialty_group",
               "diag_group", "hba1c_group", "hba1c_tested", "med_change", "diabetes_med"]
NUMERIC = ["time_in_hospital", "num_lab_procedures", "num_procedures", "num_medications",
           "number_diagnoses", "number_outpatient", "number_emergency", "number_inpatient"]


# ---------------------------------------------------------------------------
# 1. Table 1
# ---------------------------------------------------------------------------
def table_one(df: pd.DataFrame) -> pd.DataFrame:
    readmitted = df[df["readmit_30"] == 1]
    not_readmitted = df[df["readmit_30"] == 0]
    rows = []

    for var in CATEGORICAL:
        counts = pd.crosstab(df[var], df["readmit_30"])
        chi2, p, _, _ = stats.chi2_contingency(counts)
        for level in counts.index:
            rows.append({
                "variable": var, "level": str(level),
                "readmitted_<30d": f"{counts.loc[level, 1]:,} ({100 * counts.loc[level, 1] / len(readmitted):.1f}%)",
                "not_readmitted": f"{counts.loc[level, 0]:,} ({100 * counts.loc[level, 0] / len(not_readmitted):.1f}%)",
                "readmit_rate_pct": round(100 * counts.loc[level, 1] / counts.loc[level].sum(), 1),
                "test": "chi-square", "p": p,
            })

    for var in NUMERIC:
        def median_iqr(x):
            q1, med, q3 = np.percentile(x, [25, 50, 75])
            return f"{med:g} [{q1:g}-{q3:g}]"
        _, p = stats.mannwhitneyu(readmitted[var], not_readmitted[var])
        rows.append({"variable": var, "level": "median [IQR]",
                     "readmitted_<30d": median_iqr(readmitted[var]),
                     "not_readmitted": median_iqr(not_readmitted[var]),
                     "readmit_rate_pct": np.nan, "test": "Mann-Whitney", "p": p})

    header = {"variable": "N", "level": "",
              "readmitted_<30d": f"{len(readmitted):,}", "not_readmitted": f"{len(not_readmitted):,}",
              "readmit_rate_pct": round(100 * df["readmit_30"].mean(), 1), "test": "", "p": np.nan}
    return pd.DataFrame([header, *rows])


# ---------------------------------------------------------------------------
# 2. Chi-square tests with effect sizes
# ---------------------------------------------------------------------------
def chi_square_test(df: pd.DataFrame, exposure: str, label: str) -> dict:
    """
    2x2 table exposure (rows) x readmit_30 (columns).
    Risk difference = rate(exposed) - rate(unexposed), Wald 95% CI.
    """
    exposed, unexposed = df[df[exposure] == 1], df[df[exposure] == 0]
    p1, n1 = exposed["readmit_30"].mean(), len(exposed)
    p0, n0 = unexposed["readmit_30"].mean(), len(unexposed)
    risk_diff = p1 - p0
    se = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)

    # Table2x2 wants [[exposed & outcome, exposed & no outcome], [unexposed ...]]
    table = np.array([[exposed["readmit_30"].sum(), n1 - exposed["readmit_30"].sum()],
                      [unexposed["readmit_30"].sum(), n0 - unexposed["readmit_30"].sum()]])
    chi2, p, _, _ = stats.chi2_contingency(table)
    odds = Table2x2(table)
    cramers_v = np.sqrt(chi2 / table.sum())     # for a 2x2 table V = sqrt(chi2 / N)

    return {"test": "chi-square", "comparison": label,
            "group_1": f"{exposure}=1", "n_1": n1, "value_1": p1,
            "group_0": f"{exposure}=0", "n_0": n0, "value_0": p0,
            "statistic": chi2, "p": p,
            "effect_size_name": "risk difference", "effect_size": risk_diff,
            "effect_ci_low": risk_diff - 1.96 * se, "effect_ci_high": risk_diff + 1.96 * se,
            "OR": odds.oddsratio, "OR_ci_low": odds.oddsratio_confint()[0],
            "OR_ci_high": odds.oddsratio_confint()[1], "cramers_v": cramers_v}


def mann_whitney_test(df: pd.DataFrame, variable: str) -> dict:
    """
    Compare a skewed count (e.g. days in hospital) between readmitted and not.
    Rank-biserial r = 2*U/(n1*n0) - 1: +1 = readmitted always higher, 0 = no difference.
    """
    x1 = df.loc[df["readmit_30"] == 1, variable]
    x0 = df.loc[df["readmit_30"] == 0, variable]
    u, p = stats.mannwhitneyu(x1, x0, alternative="two-sided")
    r = 2 * u / (len(x1) * len(x0)) - 1
    return {"test": "Mann-Whitney", "comparison": f"{variable} by readmission",
            "group_1": "readmit_30=1", "n_1": len(x1), "value_1": x1.median(),
            "group_0": "readmit_30=0", "n_0": len(x0), "value_0": x0.median(),
            "statistic": u, "p": p,
            "effect_size_name": "rank-biserial r", "effect_size": r,
            "effect_ci_low": np.nan, "effect_ci_high": np.nan}


# ---------------------------------------------------------------------------
# 3. Rates with confidence intervals
# ---------------------------------------------------------------------------
def readmission_rates(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    rates = (df.groupby(by, observed=True)["readmit_30"]
               .agg(n="size", readmitted="sum").reset_index())
    rates["rate"] = rates["readmitted"] / rates["n"]
    rates["ci_low"], rates["ci_high"] = wilson_ci(rates["readmitted"], rates["n"])
    return rates


def main() -> None:
    df = load_curated(first_encounter_only=True)
    print(f"Sample: {len(df):,} first encounters, readmission <30d = {df['readmit_30'].mean():.2%}")

    save_result(table_one(df), "table1")

    tests = pd.DataFrame([
        chi_square_test(df, "hba1c_tested", "Readmission <30d vs HbA1c tested"),
        chi_square_test(df, "med_change", "Readmission <30d vs diabetes medication changed"),
        mann_whitney_test(df, "time_in_hospital"),
        mann_whitney_test(df, "num_lab_procedures"),
    ])
    print(tests[["comparison", "value_1", "value_0", "p", "effect_size_name", "effect_size"]]
          .round(4).to_string(index=False))
    save_result(tests, "tests")

    by_diag = readmission_rates(df, ["diag_group", "hba1c_tested"])
    by_diag["hba1c"] = by_diag["hba1c_tested"].map({0: "Not tested", 1: "Tested"})
    save_result(by_diag, "readmit_rate_by_diag_hba1c")
    save_result(readmission_rates(df, ["hba1c_group"]), "readmit_rate_by_hba1c_group")


if __name__ == "__main__":
    main()
