"""
Analysis 04 — Missing data (keyword: "missing data").

Three variables in the adjusted model have missing values:
    race (~2%), payer (~40%), medical specialty (~49%).
(weight, ~97% missing, was already dropped by the pipeline.)

Part 1 — Mechanism. MCAR (missing completely at random) means missingness is
         unrelated to anything. If missingness differs by age, admission source,
         readmission ... the data are NOT MCAR. They may be MAR (explained by
         observed variables) or MNAR (explained by the missing value itself,
         which cannot be tested from the data).

Part 2 — Compare three ways of handling the missing values in the SAME model:
   (a) complete-case : drop every row with a missing value
   (b) missing category : treat "Missing" as its own category (main analysis)
   (c) multiple imputation by chained equations (MICE), m = 5:
         - start by filling gaps with random observed values
         - repeat 5 cycles: for each variable, fit a multinomial logistic model
           on the rows where it is observed (bootstrap sample -> proper
           imputation), predict probabilities for the missing rows and DRAW a
           category from them
         - fit the analysis model on each of the 5 completed data sets
         - pool the 5 results with Rubin's rules

Sample: first encounter per patient.
Writes: results/missingness_mechanism.csv, results/missing_data_comparison.csv
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from helpers import (RANDOM_SEED, formula, load_curated, pretty_term, save_result,
                     tidy_odds_ratios)

N_IMPUTATIONS = 5
N_CYCLES = 5
INCOMPLETE = ["race_mi", "payer_mi", "specialty_mi"]     # variables with missing values

# Reference level (first) for each incomplete variable
LEVELS = {
    "race_mi": ["Caucasian", "AfricanAmerican", "Hispanic", "Asian", "Other"],
    "payer_mi": ["Medicare", "Medicaid", "Private / HMO", "Self-pay", "Other"],
    "specialty_mi": ["Internal medicine", "Family/general practice", "Cardiology",
                     "Surgery", "Emergency/trauma", "Other"],
}

# Variables (always complete) used to predict the missing values in MICE.
# The outcome is included on purpose: imputation models must contain it.
IMPUTATION_PREDICTORS_CAT = ["age_group", "gender", "admission_type_group",
                             "admission_source_group", "discharge_group", "diag_group"]
IMPUTATION_PREDICTORS_NUM = ["readmit_30", "hba1c_tested", "time_in_hospital",
                             "num_lab_procedures", "num_medications", "number_diagnoses",
                             "number_outpatient", "number_emergency", "number_inpatient"]


def group_payer(payer: pd.Series) -> pd.Series:
    """17 payer codes -> 5 groups; missing stays missing."""
    mapping = {"MC": "Medicare", "MD": "Medicaid", "SP": "Self-pay",
               "HM": "Private / HMO", "BC": "Private / HMO", "UN": "Private / HMO",
               "CM": "Private / HMO", "PO": "Private / HMO", "CP": "Private / HMO"}
    return payer.map(lambda x: x if pd.isna(x) else mapping.get(x, "Other"))


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Add the three incomplete variables, with real NaN for missing values."""
    df = df.copy()
    df["race_mi"] = df["race"]
    df["payer_mi"] = group_payer(df["payer_code"])
    df["specialty_mi"] = df["specialty_group"].astype(str).replace("Missing", np.nan)
    for column, levels in LEVELS.items():
        df[column] = pd.Categorical(df[column], categories=levels)
    return df


# ---------------------------------------------------------------------------
# Part 1: missingness mechanism
# ---------------------------------------------------------------------------
def missingness_mechanism(df: pd.DataFrame) -> pd.DataFrame:
    """Is being missing associated with observed variables? (chi-square tests)"""
    rows = []
    for column in INCOMPLETE:
        is_missing = df[column].isna()
        for other in ["readmit_30", "age_group", "admission_source_group",
                      "discharge_group", "hba1c_tested"]:
            table = pd.crosstab(is_missing, df[other])
            chi2, p, dof, _ = stats.chi2_contingency(table)
            rows.append({"variable": column.replace("_mi", ""),
                         "pct_missing": 100 * is_missing.mean(),
                         "associated_with": other, "chi2": chi2, "dof": dof, "p": p,
                         "readmit_rate_if_missing": df.loc[is_missing, "readmit_30"].mean(),
                         "readmit_rate_if_observed": df.loc[~is_missing, "readmit_30"].mean()})
    out = pd.DataFrame(rows)
    out["conclusion"] = np.where(out["p"] < 0.05, "not MCAR (depends on observed data)",
                                 "no evidence against MCAR")
    return out


# ---------------------------------------------------------------------------
# Part 2: the analysis model
# ---------------------------------------------------------------------------
def analysis_formula() -> str:
    """Same model for all three approaches. race/specialty come from the *_mi columns."""
    return formula("readmit_30", "hba1c_tested", "C(diag_group)",
                   "C(race_mi)", "C(payer_mi)", "C(specialty_mi)",
                   drop=("C(race_cat)", "C(specialty_group)"))


def fit_logit(data: pd.DataFrame):
    return smf.logit(analysis_formula(), data=data).fit(disp=False, maxiter=200)


def complete_case(df: pd.DataFrame):
    complete = df.dropna(subset=INCOMPLETE)
    print(f"  (a) complete-case: {len(complete):,} of {len(df):,} rows kept "
          f"({100 * len(complete) / len(df):.0f}%)")
    return fit_logit(complete)


def missing_category(df: pd.DataFrame):
    filled = df.copy()
    for column in INCOMPLETE:
        filled[column] = filled[column].cat.add_categories("Missing").fillna("Missing")
    return fit_logit(filled)


# ---------------------------------------------------------------------------
# Part 2c: MICE
# ---------------------------------------------------------------------------
def design_matrix(data: pd.DataFrame, exclude: str) -> np.ndarray:
    """Predictors for imputing `exclude`: always-complete variables + the other incomplete ones."""
    categorical = IMPUTATION_PREDICTORS_CAT + [c for c in INCOMPLETE if c != exclude]
    X = pd.get_dummies(data[categorical].astype(str), drop_first=True).astype(float)
    numeric = StandardScaler().fit_transform(data[IMPUTATION_PREDICTORS_NUM])
    return np.hstack([X.to_numpy(), numeric])


def impute_once(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Create ONE completed data set by chained equations."""
    data = df.copy()
    missing_mask = {c: data[c].isna().to_numpy() for c in INCOMPLETE}

    # Start: fill each gap with a random observed value of the same variable
    for column in INCOMPLETE:
        observed = data.loc[~missing_mask[column], column].to_numpy()
        values = data[column].astype(object).to_numpy(copy=True)   # writable copy
        values[missing_mask[column]] = rng.choice(observed, missing_mask[column].sum())
        data[column] = pd.Categorical(values, categories=LEVELS[column])

    for _cycle in range(N_CYCLES):
        for column in INCOMPLETE:
            miss = missing_mask[column]
            X = design_matrix(data, exclude=column)
            y = data[column].astype(str).to_numpy()

            # Bootstrap the observed rows so each imputation reflects model uncertainty
            observed_idx = np.flatnonzero(~miss)
            boot = rng.choice(observed_idx, size=len(observed_idx), replace=True)
            model = LogisticRegression(max_iter=500)
            model.fit(X[boot], y[boot])

            # Draw a category for every missing row from its predicted probabilities
            probs = model.predict_proba(X[miss])
            cumulative = probs.cumsum(axis=1)
            draws = (rng.random((len(probs), 1)) < cumulative).argmax(axis=1)
            values = data[column].astype(object).to_numpy(copy=True)   # writable copy
            values[miss] = model.classes_[draws]
            data[column] = pd.Categorical(values, categories=LEVELS[column])
    return data


def rubin_pool(results: list) -> pd.DataFrame:
    """
    Rubin's rules for m imputations, on the log-odds scale:
      estimate  Q = mean of the m estimates
      within    W = mean of the m variances
      between   B = variance of the m estimates
      total     T = W + (1 + 1/m) * B
      df        = (m - 1) * (1 + W / ((1 + 1/m) * B))^2   -> t distribution
    """
    m = len(results)
    estimates = pd.concat([r.params for r in results], axis=1)
    variances = pd.concat([r.bse ** 2 for r in results], axis=1)
    Q = estimates.mean(axis=1)
    W = variances.mean(axis=1)
    B = estimates.var(axis=1, ddof=1)
    T = W + (1 + 1 / m) * B
    dof = (m - 1) * (1 + W / ((1 + 1 / m) * B)) ** 2
    t_crit = pd.Series(stats.t.ppf(0.975, dof), index=Q.index)
    se = np.sqrt(T)
    return pd.DataFrame({
        "term": Q.index, "log_or": Q.values, "se": se.values,
        "ci_low_log": (Q - t_crit * se).values, "ci_high_log": (Q + t_crit * se).values,
        "p": 2 * stats.t.sf(np.abs(Q / se).values, dof.values),
        "fraction_missing_info": ((1 + 1 / m) * B / T).values,
    })


def mice(df: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(RANDOM_SEED)
    fits = []
    for k in range(N_IMPUTATIONS):
        completed = impute_once(df, rng)
        fits.append(fit_logit(completed))
        print(f"  (c) MICE imputation {k + 1}/{N_IMPUTATIONS} done")
    pooled = rubin_pool(fits)

    return pd.DataFrame({
        "model": f"mice_m{N_IMPUTATIONS}",
        "term": [pretty_term(t) for t in pooled["term"]],
        "OR": np.exp(pooled["log_or"]),
        "ci_low": np.exp(pooled["ci_low_log"]), "ci_high": np.exp(pooled["ci_high_log"]),
        "p": pooled["p"], "se": pooled["se"],
        "fraction_missing_info": pooled["fraction_missing_info"],
    }).query("term != 'Intercept'")


def main() -> None:
    df = prepare(load_curated(first_encounter_only=True))
    print(f"Sample: {len(df):,} first encounters")

    mechanism = missingness_mechanism(df)
    print(mechanism.pivot_table(index="variable", columns="associated_with", values="p")
          .map(lambda p: f"{p:.1g}").to_string())
    save_result(mechanism, "missingness_mechanism")

    print("Fitting the same model with three missing-data approaches:")
    comparison = pd.concat([
        tidy_odds_ratios(complete_case(df), "complete_case").assign(n=len(df.dropna(subset=INCOMPLETE))),
        tidy_odds_ratios(missing_category(df), "missing_category").assign(n=len(df)),
        mice(df).assign(n=len(df)),
    ])
    save_result(comparison, "missing_data_comparison")

    key = comparison[comparison["term"].isin(["hba1c_tested", "number_inpatient",
                                              "discharge_group: Care facility (SNF/ICF/nursing)",
                                              "payer_mi: Medicaid", "specialty_mi: Surgery"])]
    print(key.pivot_table(index="term", columns="model", values="OR").round(3).to_string())


if __name__ == "__main__":
    main()
