"""
Analysis 01 — Sample size and power (topic keyword: "sample size").

Questions
  1. How many patients per group are needed to detect a drop in 30-day
     readmission from 11% to 9% (alpha = 0.05 two-sided, power = 80%)?
  2. Do our actual groups (HbA1c tested vs not; medication changed vs not)
     reach that size? What is the smallest difference we can detect?
  3. Which subgroups (race, age, diagnosis) are too small (underpowered)?

Method: two-sample comparison of proportions with Cohen's effect size
h = 2*asin(sqrt(p1)) - 2*asin(sqrt(p2)) and the normal approximation
(statsmodels NormalIndPower).

Sample: first encounter per patient (independent observations).
Writes: results/power_requirement.csv, results/power_subgroups.csv
"""
import numpy as np
import pandas as pd
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize

from helpers import load_curated, save_result

ALPHA = 0.05
POWER = 0.80
P_CONTROL, P_TREATED = 0.11, 0.09          # the difference we want to be able to detect
power_analysis = NormalIndPower()


def required_n_per_group(p1: float, p2: float, ratio: float = 1.0) -> float:
    """n in group 1 needed to detect p1 vs p2 (group 2 has ratio * n)."""
    h = proportion_effectsize(p1, p2)
    return power_analysis.solve_power(effect_size=h, alpha=ALPHA, power=POWER,
                                      ratio=ratio, alternative="two-sided")


def power_for(p1: float, p2: float, n1: int, n2: int) -> float:
    """Power to detect p1 vs p2 with the given group sizes."""
    h = proportion_effectsize(p1, p2)
    return power_analysis.power(effect_size=h, nobs1=n1, alpha=ALPHA, ratio=n2 / n1)


def minimum_detectable_rate(p1: float, n1: int, n2: int) -> float:
    """
    Smallest rate p2 (< p1) we can detect with 80% power.
    Solve for Cohen's h, then convert h back to a proportion:
        h = 2*asin(sqrt(p1)) - 2*asin(sqrt(p2))  =>  p2 = sin(asin(sqrt(p1)) - h/2)^2
    """
    h = power_analysis.solve_power(nobs1=n1, alpha=ALPHA, power=POWER, ratio=n2 / n1)
    return float(np.sin(np.arcsin(np.sqrt(p1)) - h / 2) ** 2)


def compare_groups(df: pd.DataFrame, group_column: str, label: str) -> dict:
    """Actual group sizes for one binary exposure, and what they can detect."""
    exposed = df[df[group_column] == 1]
    unexposed = df[df[group_column] == 0]
    base_rate = unexposed["readmit_30"].mean()
    n1, n2 = len(unexposed), len(exposed)
    return {
        "comparison": label,
        "n_unexposed": n1, "n_exposed": n2,
        "rate_unexposed": base_rate, "rate_exposed": exposed["readmit_30"].mean(),
        "n_required_per_group_equal_sizes": np.ceil(required_n_per_group(P_CONTROL, P_TREATED)),
        "power_to_detect_11_vs_9": power_for(P_CONTROL, P_TREATED, n1, n2),
        "min_detectable_rate_exposed": minimum_detectable_rate(base_rate, n1, n2),
    }


def subgroup_power(df: pd.DataFrame, by: str) -> pd.DataFrame:
    """
    Within each subgroup: can we detect an 11% vs 9% difference between
    HbA1c-tested and untested patients?
    """
    rows = []
    for level, sub in df.groupby(by, observed=True):
        n_tested = int(sub["hba1c_tested"].sum())
        n_untested = len(sub) - n_tested
        power = power_for(P_CONTROL, P_TREATED, n_untested, n_tested) if n_tested > 0 else 0.0
        rows.append({"variable": by, "level": str(level), "n": len(sub),
                     "n_tested": n_tested, "n_untested": n_untested,
                     "readmit_rate": sub["readmit_30"].mean(),
                     "power_11_vs_9": power, "underpowered": power < POWER})
    return pd.DataFrame(rows)


def main() -> None:
    df = load_curated(first_encounter_only=True)
    print(f"Sample: {len(df):,} first encounters")

    n_equal = required_n_per_group(P_CONTROL, P_TREATED)
    print(f"Required n per group (11% vs 9%, equal groups): {np.ceil(n_equal):,.0f}")

    requirement = pd.DataFrame([
        compare_groups(df, "hba1c_tested", "HbA1c tested vs not tested"),
        compare_groups(df, "med_change", "Medication changed vs not changed"),
    ])
    print(requirement.round(3).to_string(index=False))
    save_result(requirement, "power_requirement")

    subgroups = pd.concat([subgroup_power(df, v) for v in ["race_cat", "age_group", "diag_group"]])
    print("\nUnderpowered subgroups (HbA1c tested vs not, 11% vs 9%):")
    print(subgroups[subgroups["underpowered"]][["variable", "level", "n", "n_tested", "power_11_vs_9"]]
          .round(2).to_string(index=False))
    save_result(subgroups, "power_subgroups")


if __name__ == "__main__":
    main()
