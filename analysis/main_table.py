"""
Main results table: prior-year hospital admissions and 30-day readmission.

For each group of prior-year inpatient admissions (0 / 1 / 2 / >=3) the table gives:
  - early readmissions / total encounters
  - rate (%)
  - crude OR (95% CI)           : logistic regression, readmit_30 ~ group
  - age-adjusted OR (95% CI)    : logistic regression, readmit_30 ~ group + age (10-year bands)
and a total row.

Data   : data/curated/encounters.parquet, ALL cleaned encounters (n = 99,340).
Reference group: 0 prior admissions.
95% CI : cluster-robust standard errors by patient (patient_nbr), because the same
         patient can have several encounters.

Writes : results/main_table.csv      (numbers)
         results/main_table.md       (formatted table)
Run    : python analysis/main_table.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

# Paths are defined once, in pipeline/common.py
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from common import CURATED_FILE, RESULTS_DIR  # noqa: E402

GROUPS = ["0", "1", "2", "3+"]                       # "0" first = reference group
LABELS = {"0": "0", "1": "1", "2": "2", "3+": "≥3"}


def load_data() -> pd.DataFrame:
    """All encounters, with prior-year inpatient admissions grouped as 0 / 1 / 2 / 3+."""
    df = pd.read_parquet(CURATED_FILE, columns=["patient_nbr", "readmit_30", "number_inpatient", "age"])
    df["prior_adm"] = pd.Categorical(df["number_inpatient"].clip(upper=3).astype(str).replace({"3": "3+"}),
                                     categories=GROUPS)
    return df


def odds_ratios(df: pd.DataFrame, formula: str) -> pd.DataFrame:
    """Logistic regression; OR and 95% CI (cluster-robust by patient) for each exposure group."""
    result = smf.logit(formula, data=df).fit(
        disp=False, cov_type="cluster", cov_kwds={"groups": df["patient_nbr"]})
    terms = [f"C(prior_adm)[T.{g}]" for g in GROUPS[1:]]
    ci = result.conf_int().loc[terms]
    return pd.DataFrame({"OR": np.exp(result.params[terms]).values,
                         "ci_low": np.exp(ci[0]).values,
                         "ci_high": np.exp(ci[1]).values}, index=GROUPS[1:])


def build_table(df: pd.DataFrame) -> pd.DataFrame:
    counts = df.groupby("prior_adm", observed=True)["readmit_30"].agg(events="sum", n="count")
    crude = odds_ratios(df, "readmit_30 ~ C(prior_adm)")
    adjusted = odds_ratios(df, "readmit_30 ~ C(prior_adm) + C(age)")

    rows = []
    for g in GROUPS:
        row = {"prior_admissions": LABELS[g], "events": int(counts.loc[g, "events"]),
               "n": int(counts.loc[g, "n"])}
        row["rate"] = row["events"] / row["n"]
        for name, table in [("crude", crude), ("adjusted", adjusted)]:
            if g == GROUPS[0]:                       # reference group
                row.update({f"{name}_OR": 1.0, f"{name}_ci_low": np.nan, f"{name}_ci_high": np.nan})
            else:
                row.update({f"{name}_OR": table.loc[g, "OR"], f"{name}_ci_low": table.loc[g, "ci_low"],
                            f"{name}_ci_high": table.loc[g, "ci_high"]})
        rows.append(row)
    total = {"prior_admissions": "Total", "events": int(df["readmit_30"].sum()), "n": len(df)}
    total["rate"] = total["events"] / total["n"]
    rows.append(total)
    return pd.DataFrame(rows)


def number(x: float, digits: int = 2) -> str:
    """1234.5 -> '1,234.50' (comma for thousands, dot for decimals)."""
    return f"{x:,.{digits}f}"


def to_markdown(table: pd.DataFrame) -> str:
    lines = ["| Prior-year hospital admissions | Early readmissions / total encounters | Rate "
             "| Crude OR (95% CI) | Adjusted OR (95% CI) |",
             "|---|---:|---:|---:|---:|"]
    for r in table.itertuples():
        counts = f"{number(r.events, 0)} / {number(r.n, 0)}"
        rate = f"{number(100 * r.rate)}%"
        if r.prior_admissions == "Total":
            crude = adjusted = "—"
        elif r.prior_admissions == LABELS[GROUPS[0]]:
            crude = adjusted = "1.00 (reference)"
        else:
            crude = f"{number(r.crude_OR)} ({number(r.crude_ci_low)}–{number(r.crude_ci_high)})"
            adjusted = (f"{number(r.adjusted_OR)} ({number(r.adjusted_ci_low)}–"
                        f"{number(r.adjusted_ci_high)})")
        lines.append(f"| {r.prior_admissions} | {counts} | {rate} | {crude} | {adjusted} |")
    return ("\n".join(lines) + "\n\nAdjusted OR: adjusted for age (10-year bands). "
            "95% CI: cluster-robust standard errors by patient.\n")


def main() -> None:
    df = load_data()
    table = build_table(df)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    table.round(6).to_csv(RESULTS_DIR / "main_table.csv", index=False)
    markdown = to_markdown(table)
    (RESULTS_DIR / "main_table.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    print(f"Written: {RESULTS_DIR / 'main_table.csv'}, {RESULTS_DIR / 'main_table.md'}")


if __name__ == "__main__":
    main()
