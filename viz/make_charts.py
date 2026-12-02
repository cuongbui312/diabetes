"""
Static charts for the report (Pair C).

Every figure answers one question for one user and supports one decision.
That triple is printed at the bottom of each figure and in viz/captions.md:

    User · Question · Decision

Design rules (course lectures, CLAUDE.md):
  - position on a common axis for rates; bars sorted by value
  - always show uncertainty (95% CI) for rates and odds ratios
  - colour only to highlight (grey = context); Okabe-Ito colour-blind-safe palette
  - direct labels instead of legends where possible; no pie charts; no map
    (the dataset has no hospital location)

Reads : results/*.csv (Pair B), docs/quality/*.csv and data/warehouse.duckdb (Pair A)
Writes: viz/figures/fig*.png, viz/captions.md

Run   : python viz/make_charts.py
"""
import sys
from pathlib import Path

import duckdb
import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")                      # draw to files, no window
import matplotlib.pyplot as plt            # noqa: E402
import numpy as np                         # noqa: E402
import pandas as pd                        # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from common import (CLEAN_FILE, DECODED_FILE, FIGURES_DIR, QUALITY_DIR,  # noqa: E402
                    RESULTS_DIR, WAREHOUSE_PATH, wilson_ci)

# ---------------------------------------------------------------------------
# Style
# ---------------------------------------------------------------------------
# Okabe-Ito colours (colour-blind safe). Checked with the dataviz palette
# validator: all pass; orange has low contrast on white, so it is always
# direct-labelled.
BLUE, VERMILLION, ORANGE, GREEN = "#0072B2", "#D55E00", "#E69F00", "#009E73"
GREY, LIGHT_GREY, INK, MUTED_INK = "#9A9A9A", "#D9D9D9", "#222222", "#555555"

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 200, "font.size": 10,
    "font.family": "DejaVu Sans",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#BBBBBB", "axes.labelcolor": INK, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.grid": True, "grid.color": "#EEEEEE", "grid.linewidth": 0.8,
    "axes.axisbelow": True,                # grid lines behind the bars
    "xtick.color": MUTED_INK, "ytick.color": MUTED_INK, "text.color": INK,
})

captions: list[str] = []      # collected for viz/captions.md


def finish(fig, filename: str, title: str, user: str, question: str, decision: str) -> None:
    """Add the headline title and the User · Question · Decision caption, then save."""
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, fontweight="bold")
    caption = f"User: {user}   ·   Question: {question}   ·   Decision: {decision}"
    fig.text(0.01, 0.005, caption, ha="left", va="bottom", fontsize=8.5, color=MUTED_INK, wrap=True)
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    fig.savefig(FIGURES_DIR / filename, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    captions.append(f"### {filename}\n**{title}**\n\n- **User:** {user}\n- **Question:** {question}\n"
                    f"- **Decision:** {decision}\n")
    print(f"  {filename}")


def read_result(name: str) -> pd.DataFrame:
    return pd.read_csv(RESULTS_DIR / f"{name}.csv")


# ---------------------------------------------------------------------------
# Figure 0 — exploratory overview
# ---------------------------------------------------------------------------
def fig0_eda() -> None:
    df = pd.read_parquet(CLEAN_FILE)
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))

    # Age bands (natural order, not sorted by value: age is ordinal)
    age = df["age"].value_counts().sort_index()
    axes[0, 0].bar(age.index.astype(str), age.values, color=GREY, width=0.7)
    axes[0, 0].set_title("Most patients are 50-90 years old")
    axes[0, 0].set_ylabel("Encounters")
    axes[0, 0].tick_params(axis="x", rotation=45)

    # Length of stay
    los = df["time_in_hospital"].value_counts().sort_index()
    axes[0, 1].bar(los.index, los.values, color=GREY, width=0.7)
    axes[0, 1].set_title(f"Length of stay: median {df['time_in_hospital'].median():.0f} days")
    axes[0, 1].set_xlabel("Days in hospital")

    # Outcome
    outcome = df["readmitted"].value_counts().reindex(["NO", ">30", "<30"])
    labels = ["Not readmitted", "Readmitted > 30 days", "Readmitted < 30 days"]
    colors = [GREY, GREY, BLUE]
    axes[1, 0].barh(labels, outcome.values, color=colors, height=0.6)
    for y, v in enumerate(outcome.values):
        axes[1, 0].text(v, y, f"  {v:,} ({100 * v / len(df):.1f}%)", va="center", fontsize=9)
    axes[1, 0].set_title("Outcome: 1 in 9 readmitted within 30 days")
    axes[1, 0].set_xlim(0, outcome.max() * 1.4)
    axes[1, 0].grid(axis="y", visible=False)

    # HbA1c testing
    a1c = df["A1Cresult"].value_counts().reindex(["Not measured", "Norm", ">7", ">8"])
    colors = [GREY, BLUE, BLUE, BLUE]
    axes[1, 1].barh(["Not measured", "Normal (<7%)", "7-8%", ">8%"], a1c.values, color=colors, height=0.6)
    for y, v in enumerate(a1c.values):
        axes[1, 1].text(v, y, f"  {100 * v / len(df):.1f}%", va="center", fontsize=9)
    axes[1, 1].set_title("Exposure: HbA1c measured in only 1 in 6")
    axes[1, 1].set_xlim(0, a1c.max() * 1.25)
    axes[1, 1].invert_yaxis()
    axes[1, 1].grid(axis="y", visible=False)

    finish(fig, "fig0_eda_overview.png",
           f"Exploratory overview of {len(df):,} cleaned encounters",
           "All users (shared with Pair B)", "What do the key variables look like?",
           "Confirms the outcome is rare (~11%) and HbA1c testing is uncommon, so subgroups need power checks")


# ---------------------------------------------------------------------------
# Figure 1 — missingness and data quality
# ---------------------------------------------------------------------------
def fig1_quality() -> None:
    before = pd.read_parquet(DECODED_FILE)
    completeness = pd.read_csv(QUALITY_DIR / "completeness.csv").sort_values("pct_missing_before")
    # Show only raw columns (the *_group columns just repeat diag_1/2/3)
    completeness = completeness[~completeness["column"].str.endswith("_group")]
    metrics = pd.read_csv(QUALITY_DIR / "quality_metrics.csv")

    # Layout: (a) and (b) on the top row, (c) with its long labels on the bottom row
    fig = plt.figure(figsize=(13, 11))
    grid = fig.add_gridspec(2, 2, width_ratios=[0.8, 1.6], height_ratios=[1.1, 1], hspace=0.45)

    # (a) heatmap of missing values in a random sample of 300 rows
    ax = fig.add_subplot(grid[0, 0])
    columns = completeness["column"].tolist()[::-1]
    sample = before[columns].sample(300, random_state=42).isna()
    sample = sample.sort_values(columns[:3], ascending=False)
    ax.imshow(sample.to_numpy(), aspect="auto", cmap=matplotlib.colors.ListedColormap(["#F2F2F2", BLUE]),
              interpolation="nearest")
    ax.set_xticks(range(len(columns)), columns, rotation=60, ha="right")
    ax.set_yticks([])
    ax.set_ylabel("300 random encounters")
    ax.grid(False)
    ax.set_title("(a) Missing cells (blue)")

    # (b) % missing per column, before vs after cleaning (dot plot on a common axis)
    ax = fig.add_subplot(grid[0, 1])
    y = np.arange(len(completeness))
    ax.hlines(y, 0, completeness["pct_missing_before"], color=LIGHT_GREY, linewidth=1)
    ax.scatter(completeness["pct_missing_before"], y, color=GREY, s=40, zorder=3)
    for yi, row in zip(y, completeness.itertuples()):
        after = "dropped" if np.isnan(row.pct_missing_after) else f"{row.pct_missing_after:.1f}%"
        ax.text(row.pct_missing_before + 2, yi, f"{row.pct_missing_before:.1f}% -> {after}",
                va="center", fontsize=8.5)
    ax.set_yticks(y, completeness["column"])
    ax.set_xlim(0, 140)            # room for the text labels inside the panel
    ax.set_xlabel("% missing (before -> after cleaning)")
    ax.set_title("(b) weight dropped; payer & specialty\nget a 'Missing' category")
    ax.grid(axis="y", visible=False)

    # (c) quality checks that changed or stay below 100%
    ax = fig.add_subplot(grid[1, :])
    show = metrics.dropna(subset=["after_pct"])
    show = show[(show["before_pct"] < 99.995) | (show["after_pct"] < 99.995)]
    show = show.sort_values("after_pct")
    y = np.arange(len(show))
    ax.hlines(y, show["before_pct"], show["after_pct"], color=LIGHT_GREY, linewidth=2)
    ax.scatter(show["before_pct"], y, color=GREY, s=40, zorder=3, label="Before cleaning")
    ax.scatter(show["after_pct"], y, color=BLUE, s=40, zorder=3, label="After cleaning")
    ax.set_yticks(y, [f"{d}: {c}" for d, c in zip(show["dimension"], show["check"])], fontsize=8.5)
    ax.set_xlabel("% of rows passing the check")
    ax.set_xlim(45, 103)
    ax.legend(loc="center left", frameon=False, fontsize=8.5)
    ax.set_title("(c) Quality checks below 100%")
    ax.grid(axis="y", visible=False)

    finish(fig, "fig1_missingness_quality.png",
           "Only three variables have important gaps; weight is unusable",
           "Data team (Pair A/B)", "Which variables can we trust?",
           "Drop weight; model payer and specialty with a 'Missing' category and check with MICE")


# ---------------------------------------------------------------------------
# Figure 2 — readmission by primary diagnosis x HbA1c tested
# ---------------------------------------------------------------------------
def fig2_diag_hba1c() -> None:
    rates = read_result("readmit_rate_by_diag_hba1c")
    adjusted = read_result("regression_hba1c_by_diag")
    untested = rates[rates["hba1c_tested"] == 0].set_index("diag_group")
    tested = rates[rates["hba1c_tested"] == 1].set_index("diag_group")
    order = untested["rate"].sort_values().index            # sort by value
    y = np.arange(len(order))

    fig, ax = plt.subplots(figsize=(11, 6))
    for offset, data, color, label in [(-0.15, untested, GREY, "Not tested"),
                                       (0.15, tested, BLUE, "HbA1c tested")]:
        d = data.loc[order]
        ax.errorbar(100 * d["rate"], y + offset,
                    xerr=[100 * (d["rate"] - d["ci_low"]), 100 * (d["ci_high"] - d["rate"])],
                    fmt="o", color=color, ecolor=color, elinewidth=1.5, capsize=0, markersize=7,
                    label=label)
    # Direct labels on the top row instead of a legend
    top = order[-1]
    ax.text(100 * untested.loc[top, "ci_high"] + 0.3, len(order) - 1 - 0.15, "Not tested",
            color=MUTED_INK, va="center", fontsize=9)
    ax.text(100 * tested.loc[top, "ci_high"] + 0.3, len(order) - 1 + 0.15, "HbA1c tested",
            color=BLUE, va="center", fontsize=9, fontweight="bold")

    # Adjusted OR for testing, per diagnosis group, written at the right
    adjusted = adjusted.set_index("diag_group")
    x_text = 100 * rates["ci_high"].max() + 3
    ax.text(x_text, len(order) - 0.4, "Adjusted OR of testing (95% CI)", fontsize=8.5,
            fontweight="bold", va="bottom")
    for yi, group in enumerate(order):
        row = adjusted.loc[group]
        significant = row["ci_high"] < 1 or row["ci_low"] > 1
        ax.text(x_text, yi, f"{row['OR']:.2f} ({row['ci_low']:.2f}-{row['ci_high']:.2f})",
                va="center", fontsize=8.5, color=BLUE if significant else MUTED_INK,
                fontweight="bold" if significant else "normal")
    labels = [f"{g}  (n={untested.loc[g, 'n'] + tested.loc[g, 'n']:,})" for g in order]
    ax.set_yticks(y, labels)
    ax.set_xlim(0, x_text + 9)
    ax.set_xlabel("Readmitted within 30 days (%) — first encounter per patient, 95% CI")
    ax.grid(axis="y", visible=False)
    finish(fig, "fig2_readmission_diag_hba1c.png",
           "HbA1c testing goes with lower readmission in respiratory, diabetes and injury admissions",
           "Diabetes care lead", "Is HbA1c testing linked to lower readmission, and for which diagnoses?",
           "Whether to make HbA1c testing routine, starting with the diagnosis groups where the link is clear")


# ---------------------------------------------------------------------------
# Figure 3 — forest plot: naive vs first encounter vs GEE vs imputed
# ---------------------------------------------------------------------------
FOREST_TERMS = {
    "number_inpatient": "Prior inpatient admissions (+1)",
    "number_emergency": "Prior emergency visits (+1)",
    "number_diagnoses": "Number of diagnoses (+1)",
    "time_in_hospital": "Length of stay (+1 day)",
    "discharge_group: Other hospital / rehab": "Discharged to other hospital / rehab",
    "discharge_group: Care facility (SNF/ICF/nursing)": "Discharged to care facility",
    "discharge_group: Home with health service": "Discharged home with health service",
    "age_group: 80+": "Age 80+ (vs 60-79)",
    "diag_group: Diabetes": "Primary diagnosis: diabetes (vs circulatory)",
    "hba1c_tested": "HbA1c tested",
}


def fig3_forest() -> None:
    corr = read_result("correlated_data")
    missing = read_result("missing_data_comparison")
    methods = [
        (corr, "(a) naive, all encounters", "Naive logistic (all encounters)", GREY, "o"),
        (corr, "(b) first encounter only", "First encounter only", ORANGE, "s"),
        (corr, "(d) GEE exchangeable", "GEE, clustered on patient", BLUE, "D"),
        (missing, "mice_m5", "Multiple imputation (MICE, m=5)", GREEN, "^"),
    ]
    terms = list(FOREST_TERMS)
    gee = corr[corr["model"] == "(d) GEE exchangeable"].set_index("term").loc[terms]
    terms = gee["OR"].sort_values().index.tolist()          # sort rows by GEE OR
    y = np.arange(len(terms))

    fig, ax = plt.subplots(figsize=(11, 7))
    ax.axvline(1, color=INK, linewidth=0.8)
    for i, (table, model, label, color, marker) in enumerate(methods):
        d = table[table["model"] == model].set_index("term").loc[terms]
        offset = (i - 1.5) * 0.18
        ax.errorbar(d["OR"], y + offset, xerr=[d["OR"] - d["ci_low"], d["ci_high"] - d["OR"]],
                    fmt=marker, color=color, ecolor=color, markersize=6, elinewidth=1.3,
                    capsize=0, label=label)
    ax.set_xscale("log")
    ax.set_xticks([0.7, 0.8, 1, 1.25, 1.5, 2, 2.5, 3], ["0.7", "0.8", "1", "1.25", "1.5", "2", "2.5", "3"])
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())   # no automatic "3x10^0" labels
    ax.set_yticks(y, [FOREST_TERMS[t] for t in terms])
    ax.set_xlabel("Odds ratio for readmission < 30 days (log scale, 95% CI)")
    ax.legend(loc="lower right", frameon=False, fontsize=9)
    ax.grid(axis="y", visible=False)
    ax.text(1.02, -0.9, "higher risk →", color=MUTED_INK, fontsize=8.5)
    ax.text(0.98, -0.9, "← lower risk", color=MUTED_INK, fontsize=8.5, ha="right")
    finish(fig, "fig3_forest_plot.png",
           "Prior admissions and discharge to another facility are robust risk factors under every method",
           "Clinical team", "Which risk factors hold regardless of how we handle repeated visits and missing data?",
           "Put the robust factors (prior admissions, discharge destination) on the discharge checklist")


# ---------------------------------------------------------------------------
# Figure 4 — Love plot + adjusted readmission rates (treatment efficiency)
# ---------------------------------------------------------------------------
def fig4_love_plot() -> None:
    balance = read_result("balance_smd")
    rates = read_result("adjusted_rates")
    effect = read_result("treatment_effect").set_index("model")
    balance["abs_before"] = balance["smd_unweighted"].abs()
    balance["abs_after"] = balance["smd_weighted"].abs()
    balance = balance.sort_values("abs_before").tail(20)     # 20 most imbalanced covariates

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 7), gridspec_kw={"width_ratios": [1.5, 1]})
    y = np.arange(len(balance))
    ax1.axvline(0.1, color=VERMILLION, linestyle="--", linewidth=1)
    ax1.text(0.102, len(balance) - 0.5, "0.1 = balanced", color=VERMILLION, fontsize=8.5)
    ax1.hlines(y, balance["abs_after"], balance["abs_before"], color=LIGHT_GREY)
    ax1.scatter(balance["abs_before"], y, facecolors="white", edgecolors=GREY, s=45, zorder=3,
                label="Before weighting")
    ax1.scatter(balance["abs_after"], y, color=BLUE, s=45, zorder=3, label="After IPTW")
    ax1.set_yticks(y, balance["covariate"], fontsize=8.5)
    ax1.set_xlabel("|Standardised mean difference|")
    ax1.legend(loc="lower right", frameon=False)
    ax1.set_title("(a) Love plot: 20 least balanced covariates")
    ax1.grid(axis="y", visible=False)

    groups = ["No change", "Medication changed"]
    for i, (kind, color) in enumerate([("crude", GREY), ("IPTW-adjusted", BLUE)]):
        d = rates[rates["type"] == kind].set_index("group").loc[groups]
        x = np.arange(len(groups)) + (i - 0.5) * 0.25
        ax2.errorbar(x, 100 * d["rate"], yerr=[100 * (d["rate"] - d["ci_low"]), 100 * (d["ci_high"] - d["rate"])],
                     fmt="o", color=color, markersize=8, elinewidth=1.5, capsize=0)
        for xi, v in zip(x, d["rate"]):
            ax2.text(xi + 0.05, 100 * v, f"{100 * v:.1f}%", fontsize=8.5, va="center",
                     color=MUTED_INK if kind == "crude" else BLUE)
    ax2.text(-0.25, 100 * rates["ci_high"].max() + 0.25, "grey = crude, blue = IPTW-adjusted",
             fontsize=8.5, color=MUTED_INK)
    ax2.set_xticks(range(len(groups)), groups)
    ax2.set_ylim(8, 11)
    ax2.set_ylabel("Readmitted within 30 days (%)")
    iptw = effect.loc["IPTW (propensity score weighted)"]
    ax2.set_title(f"(b) IPTW OR {iptw['OR']:.2f} ({iptw['ci_low']:.2f}-{iptw['ci_high']:.2f})")
    ax2.grid(axis="x", visible=False)
    finish(fig, "fig4_love_plot_treatment.png",
           "After balancing confounders, changing diabetes medication shows no clear link with readmission",
           "Clinician", "Does changing diabetes medication during the stay go with fewer readmissions?",
           "Keep medication review at discharge, but do not expect it alone to cut readmissions (association, not causation)")


# ---------------------------------------------------------------------------
# Figure 6 — calibration and cut-off choice
# ---------------------------------------------------------------------------
def fig6_calibration() -> None:
    cal = read_result("risk_calibration")
    cutoffs = read_result("risk_cutoffs")
    perf = read_result("risk_performance").set_index("metric")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.8))

    upper = 100 * max(cal["ci_high"].max(), cal["mean_predicted"].max()) + 2
    ax1.plot([0, upper], [0, upper], color=LIGHT_GREY, linewidth=1.5)
    ax1.text(upper * 0.72, upper * 0.66, "perfect calibration", color=MUTED_INK, fontsize=8.5, rotation=40)
    ax1.errorbar(100 * cal["mean_predicted"], 100 * cal["observed_rate"],
                 yerr=[100 * (cal["observed_rate"] - cal["ci_low"]), 100 * (cal["ci_high"] - cal["observed_rate"])],
                 fmt="o", color=BLUE, markersize=7, elinewidth=1.5, capsize=0)
    for row in cal.itertuples():
        ax1.text(100 * row.mean_predicted + 0.4, 100 * row.observed_rate - 0.9, f"D{row.decile}",
                 fontsize=8, color=MUTED_INK)
    ax1.set_xlim(0, upper)
    ax1.set_ylim(0, upper)
    ax1.set_xlabel("Mean predicted risk (%)")
    ax1.set_ylabel("Observed readmission rate (%), 95% CI")
    auc = perf.loc["AUC (test)"]
    ax1.set_title(f"(a) Calibration by risk decile — AUC {auc['value']:.2f} "
                  f"({auc['ci_low']:.2f}-{auc['ci_high']:.2f})")

    x = cutoffs["flag_top_pct"]
    ax2.plot(x, 100 * cutoffs["sensitivity"], "-o", color=BLUE, linewidth=2, markersize=7)
    ax2.plot(x, 100 * cutoffs["ppv"], "-s", color=VERMILLION, linewidth=2, markersize=7)
    ax2.text(x.iloc[-1] + 2, 100 * cutoffs["sensitivity"].iloc[-1], "Readmissions caught\n(sensitivity)",
             color=BLUE, va="center", fontsize=9)
    ax2.text(x.iloc[-1] + 2, 100 * cutoffs["ppv"].iloc[-1], "Flagged who are\nreadmitted (PPV)",
             color=VERMILLION, va="center", fontsize=9)
    highlight = cutoffs[cutoffs["flag_top_pct"] == 20].iloc[0]
    ax2.axvline(20, color=LIGHT_GREY, linestyle="--")
    ax2.annotate(f"Top 20%: catches {100 * highlight['sensitivity']:.0f}% of readmissions,\n"
                 f"1 in {highlight['flagged_per_readmission_caught']:.1f} flagged is readmitted",
                 xy=(20, 100 * highlight["sensitivity"]), xytext=(1.5, 55), fontsize=9,
                 arrowprops={"arrowstyle": "-", "color": MUTED_INK})
    ax2.set_xlim(0, 68)
    ax2.set_ylim(0, 80)
    ax2.set_xlabel("Share of patients flagged (top % by predicted risk)")
    ax2.set_ylabel("%")
    ax2.set_title("(b) Trade-off when choosing the flagging cut-off")
    finish(fig, "fig6_risk_calibration.png",
           "The risk score is well calibrated but only moderately discriminating",
           "Discharge team", "Which patients should we flag before discharge?",
           "Choose a cut-off by nurse capacity, e.g. flag the top 20% (risk >= "
           f"{100 * highlight['risk_threshold']:.0f}%)")


# ---------------------------------------------------------------------------
# Figure 7 — storytelling slide (one takeaway, rest greyed out)
# ---------------------------------------------------------------------------
def fig7_story() -> None:
    con = duckdb.connect(str(WAREHOUSE_PATH), read_only=True)
    data = con.sql("""
        SELECT LEAST(number_inpatient, 4)  AS prior_admissions,
               COUNT(*)                    AS n,
               SUM(readmit_30)             AS readmitted
        FROM fact_encounter
        GROUP BY 1 ORDER BY 1
    """).df()
    con.close()
    data["rate"] = data["readmitted"] / data["n"]
    data["ci_low"], data["ci_high"] = wilson_ci(data["readmitted"], data["n"])
    labels = ["0", "1", "2", "3", "4 or more"]
    highlight = data["prior_admissions"] >= 2
    base = data.loc[0, "rate"]

    fig, ax = plt.subplots(figsize=(11, 6))
    colors = np.where(highlight, BLUE, LIGHT_GREY)
    ax.bar(labels, 100 * data["rate"], color=colors, width=0.62)
    ax.errorbar(labels, 100 * data["rate"],
                yerr=[100 * (data["rate"] - data["ci_low"]), 100 * (data["ci_high"] - data["rate"])],
                fmt="none", ecolor=INK, elinewidth=1, capsize=0)
    for i, row in data.iterrows():
        ax.text(i, 100 * row["ci_high"] + 0.8, f"{100 * row['rate']:.0f}%", ha="center",
                fontsize=12, fontweight="bold", color=BLUE if highlight[i] else MUTED_INK)
        ax.text(i, 0.8, f"n={int(row['n']):,}", ha="center", fontsize=8.5,
                color="white" if highlight[i] else MUTED_INK)
    share = data.loc[highlight, "n"].sum() / data["n"].sum()
    caught = data.loc[highlight, "readmitted"].sum() / data["readmitted"].sum()
    ax.annotate(f"Patients with 2+ admissions in the past year:\n"
                f"{100 * share:.0f}% of encounters, {100 * caught:.0f}% of all 30-day readmissions,\n"
                f"readmitted {data.loc[highlight, 'rate'].min() / base:.1f}-"
                f"{data.loc[highlight, 'rate'].max() / base:.1f}x as often as patients with none",
                xy=(2, 100 * data.loc[2, "rate"]), xytext=(-0.35, 100 * data["rate"].max() * 0.82),
                fontsize=11, color=INK, arrowprops={"arrowstyle": "-", "color": MUTED_INK})
    ax.set_ylabel("Readmitted within 30 days (%)")
    ax.set_xlabel("Inpatient admissions in the 12 months before this stay")
    ax.set_ylim(0, 100 * data["ci_high"].max() + 6)
    ax.grid(axis="x", visible=False)
    finish(fig, "fig7_story_slide.png",
           "Call to action: target care-transition nurses at patients with 2+ prior admissions",
           "Hospital management", "What is the one takeaway?",
           "Approve a discharge protocol: flag 2+ prior admissions (plus risk score) for a transition nurse and follow-up call")


def main() -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    print("Drawing figures:")
    fig0_eda()
    fig1_quality()
    fig2_diag_hba1c()
    fig3_forest()
    fig4_love_plot()
    fig6_calibration()
    fig7_story()
    header = ("# Figure captions\n\nGenerated by `viz/make_charts.py`. Every figure states who uses it, "
              "what question it answers and what decision it supports.\n\n"
              "Figure 5 is the interactive dashboard (`dashboard/app.py`): tab *Readmission hotspots* for the "
              "quality manager, tab *HbA1c testing* for the diabetes care lead. There is no map: the dataset "
              "has no hospital location. There are no pie charts: categories are many and rates need a "
              "common axis.\n\n")
    (FIGURES_DIR.parent / "captions.md").write_text(header + "\n".join(captions), encoding="utf-8")
    print(f"Written: {FIGURES_DIR.parent / 'captions.md'}")


if __name__ == "__main__":
    main()
