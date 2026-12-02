"""
Analysis 03 — Regression (keyword: "regression").

Model 1  Logistic regression, mirrors Strack et al. (2014):
           readmit_30 ~ hba1c_tested * diag_group + confounders
         The interaction lets the effect of HbA1c testing differ by primary
         diagnosis. From it we compute the OR of testing WITHIN each
         diagnosis group (a linear combination of coefficients).
Model 2  Logistic regression with the 4-level HbA1c group (no interaction):
           readmit_30 ~ hba1c_group + diag_group + confounders
Model 3  Count regression for the number of inpatient admissions in the year
         before the encounter: Poisson first, then negative binomial when the
         counts are over-dispersed (variance > mean). Effects are incidence
         rate ratios (IRR).

Sample: first encounter per patient (independent rows).
Writes: results/regression_logistic.csv          (all ORs of models 1 and 2)
        results/regression_hba1c_by_diag.csv      (OR of HbA1c testing per diagnosis group)
        results/regression_count_irr.csv          (IRRs of model 3)
        results/regression_fit.csv                (n, AIC, pseudo-R2, dispersion)
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import chi2

from helpers import formula, load_curated, save_result, tidy_odds_ratios


def hba1c_or_within_each_diagnosis(result, diag_levels: list[str]) -> pd.DataFrame:
    """
    In the interaction model the log-OR of testing for diagnosis group g is
        b[hba1c_tested] + b[hba1c_tested:diag_group[g]]
    (for the reference group Circulatory it is just b[hba1c_tested]).
    t_test() estimates this sum together with its 95% CI and p-value.
    """
    names = list(result.params.index)
    rows = []
    for level in diag_levels:
        contrast = np.zeros(len(names))
        contrast[names.index("hba1c_tested")] = 1
        interaction = f"hba1c_tested:C(diag_group)[T.{level}]"
        if interaction in names:                         # not present for the reference level
            contrast[names.index(interaction)] = 1
        test = result.t_test(contrast)
        low, high = test.conf_int()[0]
        rows.append({"model": "logistic_interaction", "term": f"HbA1c tested | diag_group: {level}",
                     "diag_group": level,
                     "OR": float(np.exp(test.effect[0])),
                     "ci_low": float(np.exp(low)), "ci_high": float(np.exp(high)),
                     "p": float(test.pvalue)})
    return pd.DataFrame(rows)


def main() -> None:
    df = load_curated(first_encounter_only=True)
    print(f"Sample: {len(df):,} first encounters")
    fit_rows = []

    # --- Model 1: HbA1c tested x primary diagnosis -------------------------------
    f1 = formula("readmit_30", "hba1c_tested * C(diag_group)")
    m1 = smf.logit(f1, data=df).fit(disp=False, maxiter=200)
    or_m1 = tidy_odds_ratios(m1, "logistic_interaction")
    by_diag = hba1c_or_within_each_diagnosis(m1, list(df["diag_group"].cat.categories))
    by_diag = by_diag.merge(
        df.groupby("diag_group", observed=True)["hba1c_tested"].agg(n="size", n_tested="sum")
          .reset_index().astype({"diag_group": str}), on="diag_group")
    # Likelihood-ratio test: does the interaction improve the model?
    m1_no_interaction = smf.logit(formula("readmit_30", "hba1c_tested + C(diag_group)"),
                                  data=df).fit(disp=False, maxiter=200)
    lr_stat = 2 * (m1.llf - m1_no_interaction.llf)
    lr_df = m1.df_model - m1_no_interaction.df_model
    lr_p = chi2.sf(lr_stat, lr_df)
    print(f"Model 1: interaction LR test chi2={lr_stat:.1f}, df={lr_df:.0f}, p={lr_p:.3g}")
    print(by_diag[["diag_group", "n_tested", "OR", "ci_low", "ci_high", "p"]].round(3).to_string(index=False))
    fit_rows.append({"model": "logistic_interaction", "n": int(m1.nobs), "aic": m1.aic,
                     "pseudo_r2": m1.prsquared, "note": f"interaction LR test p={lr_p:.3g} (df={lr_df:.0f})"})

    # --- Model 2: 4-level HbA1c group ---------------------------------------------
    m2 = smf.logit(formula("readmit_30", "C(hba1c_group)", "C(diag_group)"), data=df).fit(disp=False, maxiter=200)
    or_m2 = tidy_odds_ratios(m2, "logistic_hba1c_group")
    print("\nModel 2 (reference: Not measured):")
    print(or_m2[or_m2["term"].str.startswith("hba1c_group")][["term", "OR", "ci_low", "ci_high", "p"]]
          .round(3).to_string(index=False))
    fit_rows.append({"model": "logistic_hba1c_group", "n": int(m2.nobs), "aic": m2.aic,
                     "pseudo_r2": m2.prsquared, "note": ""})

    # --- Model 3: prior inpatient admissions (count) -------------------------------
    count_formula = ("number_inpatient ~ C(age_group) + C(gender) + C(race_cat) + C(diag_group)"
                     " + number_diagnoses + hba1c_tested + diabetes_med")
    poisson = smf.poisson(count_formula, data=df).fit(disp=False, maxiter=200)
    # Dispersion = Pearson chi2 / residual df. About 1 for Poisson; > 1 = over-dispersed.
    mu = poisson.predict(df)
    dispersion = (((df["number_inpatient"] - mu) ** 2 / mu).sum()) / poisson.df_resid
    negbin = smf.negativebinomial(count_formula, data=df).fit(disp=False, maxiter=300)
    print(f"\nModel 3: Poisson dispersion = {dispersion:.2f} (>1 -> use negative binomial); "
          f"AIC Poisson {poisson.aic:,.0f} vs NB {negbin.aic:,.0f}")
    irr = pd.concat([tidy_odds_ratios(poisson, "poisson_number_inpatient"),
                     tidy_odds_ratios(negbin, "negbin_number_inpatient")])
    irr = irr[irr["term"] != "alpha"].rename(columns={"OR": "IRR"})
    fit_rows += [{"model": "poisson_number_inpatient", "n": int(poisson.nobs), "aic": poisson.aic,
                  "pseudo_r2": poisson.prsquared, "note": f"Pearson dispersion={dispersion:.2f}"},
                 {"model": "negbin_number_inpatient", "n": int(negbin.nobs), "aic": negbin.aic,
                  "pseudo_r2": negbin.prsquared,
                  "note": f"alpha={negbin.params['alpha']:.2f}"}]

    save_result(pd.concat([or_m1, or_m2]), "regression_logistic")
    save_result(by_diag, "regression_hba1c_by_diag")
    save_result(irr, "regression_count_irr")
    save_result(pd.DataFrame(fit_rows), "regression_fit")


if __name__ == "__main__":
    main()
