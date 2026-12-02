"""
Analysis 07 — Risk model for 30-day readmission (supports the discharge team).

Goal: give every patient a predicted readmission risk at discharge, check that
the risk is trustworthy, and help choose a cut-off for flagging patients.

  1. Split PATIENTS (not encounters) 70% train / 30% test (seed 42), so the
     same patient never appears in both sets.
  2. Fit a logistic regression (statsmodels) on the training set with the
     variables known at discharge.
  3. On the test set:
       - Discrimination: AUC (area under the ROC curve), bootstrap 95% CI
       - Calibration: mean predicted risk vs observed rate per risk decile,
         calibration intercept and slope, Brier score
       - Cut-off table: if we flag the top 10/20/30/40% highest-risk
         patients, how many readmissions do we catch (sensitivity) and how
         many flagged patients are really readmitted (PPV)?

Sample: all encounters (patients can come back; the history counts are predictors).
Writes: results/risk_model_or.csv, results/risk_performance.csv,
        results/risk_calibration.csv, results/risk_cutoffs.csv,
        results/predicted_risk.csv
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

from helpers import RANDOM_SEED, formula, load_curated, save_result, tidy_odds_ratios, wilson_ci

RISK_FORMULA = formula("readmit_30", "C(diag_group)", "C(hba1c_group)", "diabetes_med",
                       "n_diabetes_drugs", "on_insulin")
N_BOOTSTRAP = 200


def bootstrap_auc(y: np.ndarray, p: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    """95% CI of the AUC by resampling the test set with replacement."""
    aucs = []
    for _ in range(N_BOOTSTRAP):
        idx = rng.integers(0, len(y), len(y))
        aucs.append(roc_auc_score(y[idx], p[idx]))
    return tuple(np.percentile(aucs, [2.5, 97.5]))


def calibration_by_decile(y: np.ndarray, p: np.ndarray) -> pd.DataFrame:
    """Group patients into 10 equal-size risk groups and compare predicted vs observed."""
    table = pd.DataFrame({"y": y, "p": p})
    table["decile"] = pd.qcut(table["p"], 10, labels=range(1, 11)).astype(int)
    out = table.groupby("decile").agg(n=("y", "size"), observed_n=("y", "sum"),
                                      mean_predicted=("p", "mean"),
                                      min_predicted=("p", "min"), max_predicted=("p", "max"))
    out["observed_rate"] = out["observed_n"] / out["n"]
    out["ci_low"], out["ci_high"] = wilson_ci(out["observed_n"], out["n"])
    return out.reset_index()


def cutoff_table(y: np.ndarray, p: np.ndarray) -> pd.DataFrame:
    """What happens if we flag the top k% of patients by predicted risk?"""
    rows = []
    for top_pct in [5, 10, 20, 30, 40, 50]:
        threshold = np.percentile(p, 100 - top_pct)
        flagged = p >= threshold
        tp = (flagged & (y == 1)).sum()
        rows.append({
            "flag_top_pct": top_pct, "risk_threshold": threshold, "n_flagged": int(flagged.sum()),
            "readmissions_caught": int(tp),
            "sensitivity": tp / (y == 1).sum(),                  # share of readmissions caught
            "ppv": tp / flagged.sum(),                           # share of flagged who are readmitted
            "specificity": ((~flagged) & (y == 0)).sum() / (y == 0).sum(),
            "flagged_per_readmission_caught": flagged.sum() / max(tp, 1),
        })
    return pd.DataFrame(rows)


def main() -> None:
    df = load_curated()
    rng = np.random.default_rng(RANDOM_SEED)

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=RANDOM_SEED)
    train_idx, test_idx = next(splitter.split(df, groups=df["patient_nbr"]))
    train, test = df.iloc[train_idx], df.iloc[test_idx].copy()
    assert not set(train["patient_nbr"]) & set(test["patient_nbr"]), "patient in both sets!"
    print(f"Train: {len(train):,} encounters; test: {len(test):,} encounters")

    model = smf.logit(RISK_FORMULA, data=train).fit(disp=False, maxiter=300)
    save_result(tidy_odds_ratios(model, "risk_model_logistic"), "risk_model_or")

    test["risk"] = model.predict(test)
    y, p = test["readmit_30"].to_numpy(), test["risk"].to_numpy()

    # --- Discrimination and calibration ---------------------------------------------
    auc = roc_auc_score(y, p)
    auc_low, auc_high = bootstrap_auc(y, p, rng)
    # Calibration slope/intercept: regress the outcome on the logit of the prediction.
    # Perfect calibration: intercept 0, slope 1.
    logit_p = np.log(p / (1 - p))
    cal = smf.logit("y ~ logit_p", data=pd.DataFrame({"y": y, "logit_p": logit_p})).fit(disp=False)
    performance = pd.DataFrame([
        {"metric": "AUC (test)", "value": auc, "ci_low": auc_low, "ci_high": auc_high},
        {"metric": "AUC (train)", "value": roc_auc_score(train["readmit_30"], model.predict(train)),
         "ci_low": np.nan, "ci_high": np.nan},
        {"metric": "Brier score (test)", "value": brier_score_loss(y, p), "ci_low": np.nan, "ci_high": np.nan},
        {"metric": "Brier score, always predict the mean", "value": brier_score_loss(y, np.full_like(p, y.mean())),
         "ci_low": np.nan, "ci_high": np.nan},
        {"metric": "Calibration intercept", "value": cal.params["Intercept"],
         "ci_low": cal.conf_int().loc["Intercept", 0], "ci_high": cal.conf_int().loc["Intercept", 1]},
        {"metric": "Calibration slope", "value": cal.params["logit_p"],
         "ci_low": cal.conf_int().loc["logit_p", 0], "ci_high": cal.conf_int().loc["logit_p", 1]},
        {"metric": "Observed readmission rate (test)", "value": y.mean(), "ci_low": np.nan, "ci_high": np.nan},
        {"metric": "Mean predicted risk (test)", "value": p.mean(), "ci_low": np.nan, "ci_high": np.nan},
    ])
    print(performance.round(3).to_string(index=False))
    save_result(performance, "risk_performance")

    calibration = calibration_by_decile(y, p)
    save_result(calibration, "risk_calibration")

    cutoffs = cutoff_table(y, p)
    print(cutoffs.round(3).to_string(index=False))
    save_result(cutoffs, "risk_cutoffs")

    test["risk_decile"] = pd.qcut(test["risk"], 10, labels=range(1, 11)).astype(int)
    save_result(test[["encounter_id", "patient_nbr", "risk", "risk_decile", "readmit_30"]], "predicted_risk")


if __name__ == "__main__":
    main()
