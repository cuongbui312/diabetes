"""
Analysis 05 — Correlated data (keyword: "correlated data").

Many patients have several encounters. Encounters of the same patient are
not independent (same body, same habits, same doctor), so a model that
treats them as independent gives standard errors that are TOO SMALL.

We fit the same model several ways and compare odds ratios and standard errors:
  (a) naive logistic regression on all encounters      (ignores clustering)
  (b) logistic regression on the first encounter only  (Strack's approach: one row per patient)
  (c) GEE, independence working correlation, clustered on patient_nbr
      = logistic regression with cluster-robust (sandwich) standard errors
  (d) GEE, exchangeable working correlation, clustered on patient_nbr
      -> population-average ORs with robust standard errors

Note on (d): statsmodels re-estimates the exchangeable correlation at every
iteration. On this data it diverges (a few patients with up to 40 encounters
dominate the pair-wise estimate). We therefore use a standard TWO-STEP GEE:
  step 1: estimate the within-patient correlation rho once, from the Pearson
          residuals of the independence model (c);
  step 2: fit the exchangeable GEE with rho held fixed.
The sandwich standard errors stay valid even if rho is not exact.

A mixed-effects model with a random intercept per patient (plan item d) was
tried with statsmodels BinomialBayesMixedGLM but needs more memory than a
laptop has for 70,000 random effects; R lme4::glmer would be the tool for it.

Writes: results/correlated_data.csv      (ORs of every model)
        results/correlated_summary.csv   (cluster sizes, correlation, SE ratios)
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

from helpers import formula, load_curated, save_result, tidy_odds_ratios

MODEL_FORMULA = formula("readmit_30", "hba1c_tested", "C(diag_group)")


class FixedExchangeable(sm.cov_struct.Exchangeable):
    """Exchangeable working correlation whose rho is given and never re-estimated."""

    def __init__(self, rho: float):
        super().__init__()
        self.dep_params = rho

    def update(self, params):          # statsmodels calls this every iteration: do nothing
        pass


def estimate_within_patient_correlation(df: pd.DataFrame, fitted_probability: pd.Series) -> float:
    """
    Moment estimate of the exchangeable correlation:
        rho = mean over all within-patient PAIRS of r_i * r_j  /  mean of r_i^2
    where r = Pearson residual = (y - p) / sqrt(p (1 - p)).
    For one patient, sum over pairs of r_i r_j = ((sum r)^2 - sum r^2) / 2.
    """
    p = fitted_probability
    r = (df["readmit_30"] - p) / np.sqrt(p * (1 - p))
    by_patient = pd.DataFrame({"patient": df["patient_nbr"], "r": r, "r2": r ** 2}).groupby("patient")
    sum_r = by_patient["r"].sum()
    sum_r2 = by_patient["r2"].sum()
    size = by_patient.size()
    pair_products = ((sum_r ** 2 - sum_r2) / 2).sum()
    n_pairs = (size * (size - 1) / 2).sum()
    return float(pair_products / n_pairs / (r ** 2).mean())


def main() -> None:
    all_encounters = load_curated()
    # GEE needs the rows of one patient next to each other
    all_encounters = all_encounters.sort_values(["patient_nbr", "visit_index"]).reset_index(drop=True)
    first = all_encounters[all_encounters["is_first_encounter"] == 1]

    sizes = all_encounters.groupby("patient_nbr").size()
    print(f"{len(all_encounters):,} encounters from {len(sizes):,} patients; "
          f"{(sizes > 1).sum():,} patients have 2+ encounters "
          f"({100 * (all_encounters['n_patient_encounters'] > 1).mean():.0f}% of encounters)")

    print("(a) naive logistic, all encounters ...")
    naive = smf.logit(MODEL_FORMULA, data=all_encounters).fit(disp=False, maxiter=200)

    print("(b) logistic, first encounter only ...")
    first_only = smf.logit(MODEL_FORMULA, data=first).fit(disp=False, maxiter=200)

    print("(c) GEE independence (cluster-robust SE) ...")
    gee_kwargs = dict(groups="patient_nbr", data=all_encounters, family=sm.families.Binomial())
    gee_ind = smf.gee(MODEL_FORMULA, cov_struct=sm.cov_struct.Independence(), **gee_kwargs).fit()

    print("(d) GEE exchangeable (two-step) ...")
    rho = estimate_within_patient_correlation(all_encounters, gee_ind.fittedvalues)
    print(f"    within-patient correlation of the outcome: rho = {rho:.3f}")
    gee_exch = smf.gee(MODEL_FORMULA, cov_struct=FixedExchangeable(rho), **gee_kwargs).fit(
        start_params=gee_ind.params.values)

    results = pd.concat([
        tidy_odds_ratios(naive, "(a) naive, all encounters"),
        tidy_odds_ratios(first_only, "(b) first encounter only"),
        tidy_odds_ratios(gee_ind, "(c) GEE independence"),
        tidy_odds_ratios(gee_exch, "(d) GEE exchangeable"),
    ])
    save_result(results, "correlated_data")

    # How much bigger are the robust (GEE) standard errors than the naive ones?
    se = results.pivot_table(index="term", columns="model", values="se")
    se_ratio = se["(d) GEE exchangeable"] / se["(a) naive, all encounters"]
    summary = pd.DataFrame([
        {"measure": "encounters", "value": len(all_encounters)},
        {"measure": "patients", "value": len(sizes)},
        {"measure": "patients with 2+ encounters", "value": int((sizes > 1).sum())},
        {"measure": "share of encounters from patients with 2+ encounters",
         "value": (all_encounters["n_patient_encounters"] > 1).mean()},
        {"measure": "max encounters per patient", "value": int(sizes.max())},
        {"measure": "within-patient correlation rho (exchangeable)", "value": rho},
        {"measure": "median SE ratio GEE exchangeable / naive (all terms)", "value": se_ratio.median()},
        {"measure": "SE ratio GEE / naive: number_inpatient", "value": se_ratio["number_inpatient"]},
        {"measure": "SE ratio GEE / naive: hba1c_tested", "value": se_ratio["hba1c_tested"]},
        {"measure": "readmission rate, all encounters", "value": all_encounters["readmit_30"].mean()},
        {"measure": "readmission rate, first encounters", "value": first["readmit_30"].mean()},
    ])
    save_result(summary, "correlated_summary")
    print(summary.round(4).to_string(index=False))

    key = results[results["term"].isin(["hba1c_tested", "number_inpatient", "number_emergency",
                                        "discharge_group: Care facility (SNF/ICF/nursing)"])]
    print(key.pivot_table(index="term", columns="model", values="OR").round(3).to_string())
    print(key.pivot_table(index="term", columns="model", values="se").round(4).to_string())


if __name__ == "__main__":
    main()
