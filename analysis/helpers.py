"""
Shared helpers for the statistical analyses (Pair B).

- load_curated()     : read the analysis-ready table from Pair A
- ADJUSTMENT_TERMS   : the confounders used in every adjusted model
- tidy_odds_ratios() : turn a statsmodels result into the agreed CSV format
                       (model, term, OR, ci_low, ci_high, p)
- save_result()      : write a CSV into results/
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# Make "pipeline/common.py" importable, so paths are defined in one place only.
# (This file is called helpers.py, not common.py, so the two names do not clash.)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from common import CURATED_FILE, RANDOM_SEED, RESULTS_DIR, wilson_ci  # noqa: E402,F401

# ---------------------------------------------------------------------------
# Confounders (adjustment variables), written as statsmodels/patsy formula terms.
# C(x) means "x is categorical"; the first level of the column is the reference.
# Similar to the covariates of Strack et al. (2014).
# ---------------------------------------------------------------------------
ADJUSTMENT_TERMS = [
    "C(age_group)", "C(gender)", "C(race_cat)",
    "C(admission_type_group)", "C(admission_source_group)", "C(discharge_group)",
    "C(specialty_group)",
    "time_in_hospital", "num_lab_procedures", "num_procedures", "num_medications",
    "number_diagnoses",
    "number_outpatient", "number_emergency", "number_inpatient",
]


def load_curated(first_encounter_only: bool = False) -> pd.DataFrame:
    """
    Read data/curated/encounters.parquet.

    first_encounter_only=True keeps one encounter per patient (the first one),
    which makes the rows independent. This is our MAIN analysis sample,
    as in Strack et al. (2014).
    """
    df = pd.read_parquet(CURATED_FILE)
    if first_encounter_only:
        df = df[df["is_first_encounter"] == 1].reset_index(drop=True)
    return df


def formula(outcome: str, *terms: str, adjust: bool = True, drop: tuple = ()) -> str:
    """
    Build a regression formula string, e.g.
        formula("readmit_30", "hba1c_tested") ->
        "readmit_30 ~ hba1c_tested + C(age_group) + ... "
    `drop` removes adjustment terms (e.g. when a variable is already the exposure).
    """
    adjustment = [t for t in ADJUSTMENT_TERMS if t not in drop] if adjust else []
    return f"{outcome} ~ " + " + ".join([*terms, *adjustment])


def pretty_term(term: str) -> str:
    """
    Make statsmodels term names readable:
        "C(age_group)[T.80+]"                      -> "age_group: 80+"
        "hba1c_tested:C(diag_group)[T.Injury]"     -> "hba1c_tested x diag_group: Injury"
    """
    term = re.sub(r"C\((\w+)(?:, [^)]*)?\)\[T\.(.+?)\]", r"\1: \2", term)
    return term.replace(":", " x ", term.count(":") - 1) if term.count(":") > 1 else term


def tidy_odds_ratios(result, model_name: str, exponentiate: bool = True) -> pd.DataFrame:
    """
    Convert a fitted statsmodels model into the shared result format.

    Logistic regression coefficients are log odds ratios, so exp(coef) = OR.
    Also returns the standard error of the log-OR (column `se`), used to
    compare methods for correlated and missing data.
    """
    ci = result.conf_int()
    table = pd.DataFrame({
        "model": model_name,
        "term": [pretty_term(t) for t in result.params.index],
        "OR": result.params.values,
        "ci_low": ci.iloc[:, 0].values,
        "ci_high": ci.iloc[:, 1].values,
        "p": result.pvalues.values,
        "se": result.bse.values,
    })
    if exponentiate:
        table[["OR", "ci_low", "ci_high"]] = np.exp(table[["OR", "ci_low", "ci_high"]])
    return table[table["term"] != "Intercept"].reset_index(drop=True)


def save_result(table: pd.DataFrame, name: str) -> Path:
    """Write a result table to results/<name>.csv with sensible rounding."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{name}.csv"
    table.round(6).to_csv(path, index=False)
    print(f"  -> {path.relative_to(RESULTS_DIR.parent)}")
    return path


def format_or(row) -> str:
    """'1.23 (1.10-1.38)' for printing an OR with its 95% CI."""
    return f"{row['OR']:.2f} ({row['ci_low']:.2f}-{row['ci_high']:.2f})"
