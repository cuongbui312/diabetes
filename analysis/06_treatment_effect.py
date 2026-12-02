"""
Analysis 06 — Efficiency of treatment (keyword: "efficiency of treatment").

Question: among patients who received diabetes medication, is CHANGING the
medication during the stay (dose change or new drug) associated with a
different 30-day readmission rate?

Problem: the treatment was not randomised. Sicker patients are more likely to
get a change (confounding by indication). A crude comparison is biased.

Method: propensity score + inverse probability of treatment weighting (IPTW)
  1. Propensity score (PS) = P(med_change = 1 | confounders), logistic regression.
     Only PRE-treatment confounders are used. Discharge destination is decided
     after the treatment, so it is NOT in the PS model.
  2. Stabilised weights:  treated  w = P(T=1) / PS
                          control  w = P(T=0) / (1 - PS)
     Weighting creates a pseudo-population in which the confounders are
     balanced between treated and control patients.
  3. Check balance with standardised mean differences (SMD): |SMD| < 0.1 is
     considered balanced. Shown before and after weighting (Love plot).
  4. Weighted logistic regression of readmission on treatment, with robust
     (sandwich) standard errors -> IPTW odds ratio.

The result is an ASSOCIATION adjusted for measured confounders. It is not
proof of causation: unmeasured confounders (e.g. disease severity, adherence)
may remain.

Sample: first encounter per patient, diabetes_med == 1.
Writes: results/treatment_effect.csv  (crude, regression-adjusted and IPTW ORs)
        results/balance_smd.csv       (SMD before / after weighting, per covariate)
        results/adjusted_rates.csv    (crude and IPTW-weighted readmission rates)
        results/propensity_scores.csv (PS per patient, for the overlap chart)
"""
import numpy as np
import pandas as pd
import patsy
import statsmodels.api as sm
import statsmodels.formula.api as smf

from helpers import load_curated, pretty_term, save_result, tidy_odds_ratios

# Pre-treatment confounders for the propensity score model
CONFOUNDERS = [
    "C(age_group)", "C(gender)", "C(race_cat)",
    "C(admission_type_group)", "C(admission_source_group)", "C(specialty_group)",
    "C(diag_group)", "C(A1Cresult)", "C(max_glu_serum)",
    "time_in_hospital", "num_lab_procedures", "num_procedures", "num_medications",
    "number_diagnoses", "number_outpatient", "number_emergency", "number_inpatient",
]
TREATMENT = "med_change"


def standardised_mean_differences(X: pd.DataFrame, treated: np.ndarray,
                                  weights: np.ndarray) -> pd.DataFrame:
    """
    SMD = (mean_treated - mean_control) / sqrt((var_treated + var_control) / 2)
    The denominator always uses the UNWEIGHTED variances, so before/after
    values are on the same scale.
    """
    rows = []
    for column in X.columns:
        x = X[column].to_numpy(dtype=float)
        x1, x0 = x[treated == 1], x[treated == 0]
        w1, w0 = weights[treated == 1], weights[treated == 0]
        pooled_sd = np.sqrt((x1.var() + x0.var()) / 2)
        if pooled_sd == 0:
            continue
        rows.append({
            "covariate": column,
            "smd_unweighted": (x1.mean() - x0.mean()) / pooled_sd,
            "smd_weighted": (np.average(x1, weights=w1) - np.average(x0, weights=w0)) / pooled_sd,
        })
    return pd.DataFrame(rows)


def weighted_rate(y: np.ndarray, w: np.ndarray) -> tuple[float, float, float]:
    """Weighted proportion with a robust (sandwich) 95% CI."""
    rate = np.average(y, weights=w)
    se = np.sqrt(np.sum(w ** 2 * (y - rate) ** 2)) / np.sum(w)
    return rate, rate - 1.96 * se, rate + 1.96 * se


def main() -> None:
    df = load_curated(first_encounter_only=True)
    df = df[df["diabetes_med"] == 1].reset_index(drop=True)
    treated = df[TREATMENT].to_numpy()
    print(f"Sample: {len(df):,} first encounters on diabetes medication; "
          f"{treated.sum():,} ({treated.mean():.1%}) had a medication change")

    # --- 1. Propensity score ---------------------------------------------------
    ps_formula = f"{TREATMENT} ~ " + " + ".join(CONFOUNDERS)
    ps_model = smf.logit(ps_formula, data=df).fit(disp=False, maxiter=200)
    df["ps"] = ps_model.predict(df)
    print(f"Propensity score range: treated {df.loc[treated == 1, 'ps'].min():.3f}-"
          f"{df.loc[treated == 1, 'ps'].max():.3f}, control {df.loc[treated == 0, 'ps'].min():.3f}-"
          f"{df.loc[treated == 0, 'ps'].max():.3f}")

    # --- 2. Stabilised IPTW weights ---------------------------------------------------
    p_treated = treated.mean()
    df["weight"] = np.where(treated == 1, p_treated / df["ps"], (1 - p_treated) / (1 - df["ps"]))
    print(f"Weights: mean {df['weight'].mean():.2f}, max {df['weight'].max():.2f} "
          "(stabilised weights should average about 1)")

    # --- 3. Balance --------------------------------------------------------------------
    X = patsy.dmatrix(" + ".join(CONFOUNDERS), df, return_type="dataframe").drop(columns="Intercept")
    balance = standardised_mean_differences(X, treated, df["weight"].to_numpy())
    balance["covariate"] = balance["covariate"].map(pretty_term)   # "C(x)[T.a]" -> "x: a"
    n_bad_before = (balance["smd_unweighted"].abs() > 0.1).sum()
    n_bad_after = (balance["smd_weighted"].abs() > 0.1).sum()
    print(f"Covariates with |SMD| > 0.1: {n_bad_before} before weighting, {n_bad_after} after")
    save_result(balance, "balance_smd")

    # --- 4. Effect estimates ------------------------------------------------------------
    crude = smf.logit(f"readmit_30 ~ {TREATMENT}", data=df).fit(disp=False)
    adjusted = smf.logit(f"readmit_30 ~ {TREATMENT} + " + " + ".join(CONFOUNDERS),
                         data=df).fit(disp=False, maxiter=200)
    # Weighted GLM; HC0 = robust sandwich standard errors (required with weights)
    iptw = smf.glm(f"readmit_30 ~ {TREATMENT}", data=df, family=sm.families.Binomial(),
                   var_weights=df["weight"]).fit(cov_type="HC0")

    effects = pd.concat([
        tidy_odds_ratios(crude, "crude"),
        tidy_odds_ratios(adjusted, "regression-adjusted"),
        tidy_odds_ratios(iptw, "IPTW (propensity score weighted)"),
    ])
    effects = effects[effects["term"] == TREATMENT].assign(
        n=len(df), n_treated=int(treated.sum()),
        max_abs_smd_before=balance["smd_unweighted"].abs().max(),
        max_abs_smd_after=balance["smd_weighted"].abs().max())
    print(effects[["model", "OR", "ci_low", "ci_high", "p"]].round(3).to_string(index=False))
    save_result(effects, "treatment_effect")

    # --- 5. Crude and weighted readmission rates per group ------------------------------
    rate_rows = []
    for group_value, label in [(1, "Medication changed"), (0, "No change")]:
        mask = treated == group_value
        y = df.loc[mask, "readmit_30"].to_numpy()
        for kind, w in [("crude", np.ones(mask.sum())), ("IPTW-adjusted", df.loc[mask, "weight"].to_numpy())]:
            rate, low, high = weighted_rate(y, w)
            rate_rows.append({"group": label, "type": kind, "n": int(mask.sum()),
                              "rate": rate, "ci_low": low, "ci_high": high})
    rates = pd.DataFrame(rate_rows)
    print(rates.round(4).to_string(index=False))
    save_result(rates, "adjusted_rates")

    save_result(df[["encounter_id", TREATMENT, "ps", "weight", "readmit_30"]], "propensity_scores")


if __name__ == "__main__":
    main()
