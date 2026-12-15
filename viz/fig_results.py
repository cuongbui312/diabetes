"""
Section 5: main results — prior-year admissions and 30-day readmission.

  Table 4   tab04_main_table        events / encounters, rate, crude and age-adjusted OR (95% CI)
  Figure 8  fig08_rate_and_events   rate (with 95% CI) and number of early readmissions, side by side
  Figure 9  fig09_forest_plot       crude and adjusted OR, log axis

Reads : results/main_table.csv (written by analysis/main_table.py),
        analysis/main_table.py (to confirm the model formula and the CI method),
        data/curated/encounters.parquet (to re-count events and encounters).
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.transforms import blended_transform_factory

from vizkit import (BLUE, GREY, INK, LIGHT, MUTED, Entry, check, fmt_int, fmt_num, footer, pct_axis,
                    register, save_figure, save_table)
from common import CURATED_FILE, RESULTS_DIR, ROOT, wilson_ci

CRUDE_COLOR = "#555555"
LABEL = {"0": "0", "1": "1", "2": "2", "≥3": "≥3", "Total": "Total"}

# Benchmarks of the reported version (checked, never used as input)
BENCHMARK = {"events": 11314, "n": 99340, "rates": [8.59, 13.25, 17.93, 26.40],
             "adj_3plus": (3.83, 3.56, 4.12)}


def or_text(o, lo, hi) -> str:
    return f"{fmt_num(o)} ({fmt_num(lo)}–{fmt_num(hi)})"


def load() -> pd.DataFrame:
    table = pd.read_csv(RESULTS_DIR / "main_table.csv", dtype={"prior_admissions": str})
    source = (ROOT / "analysis" / "main_table.py").read_text()
    check("Table 4: adjusted model in analysis/main_table.py is C(prior_adm) + C(age)",
          'readmit_30 ~ C(prior_adm) + C(age)' in source, "adjusted for age (10-year bands)")
    check("Table 4: 95% CI uses cluster-robust standard errors by patient_nbr",
          'cov_type="cluster"' in source and 'df["patient_nbr"]' in source, "cov_type='cluster', groups=patient_nbr")

    curated = pd.read_parquet(CURATED_FILE, columns=["number_inpatient", "readmit_30"])
    grp = curated["number_inpatient"].clip(upper=3).map({0: "0", 1: "1", 2: "2", 3: "≥3"})
    recount = curated.groupby(grp)["readmit_30"].agg(events="sum", n="count")
    body = table[table["prior_admissions"] != "Total"].set_index("prior_admissions")
    check("Table 4: events and encounters match a recount of data/curated/encounters.parquet",
          (body[["events", "n"]] == recount.loc[body.index]).all().all(), "4/4 groups")
    total = table[table["prior_admissions"] == "Total"].iloc[0]
    check("Table 4: Total row = sum of the groups", total["events"] == body["events"].sum()
          and total["n"] == body["n"].sum(), f"{fmt_int(total['events'])} / {fmt_int(total['n'])}")
    check("Table 4: total matches the reported benchmark (11,314 / 99,340)",
          (total["events"], total["n"]) == (BENCHMARK["events"], BENCHMARK["n"]),
          f"{fmt_int(total['events'])} / {fmt_int(total['n'])}")
    rates = list(np.round(100 * body["rate"], 2))
    check("Table 4: group rates match the benchmark (8.59 / 13.25 / 17.93 / 26.40%)",
          rates == BENCHMARK["rates"], " / ".join(fmt_num(r) for r in rates))
    adj = tuple(np.round(body.loc["≥3", ["adjusted_OR", "adjusted_ci_low", "adjusted_ci_high"]].astype(float), 2))
    check("Table 4: adjusted OR for ≥3 matches the benchmark 3.83 (3.56–4.12)", adj == BENCHMARK["adj_3plus"],
          or_text(*adj))
    table["ci_low"], table["ci_high"] = wilson_ci(table["events"], table["n"])
    return table


def table_main(table: pd.DataFrame) -> None:
    rows = []
    for r in table.itertuples():
        if r.prior_admissions == "Total":
            crude = adjusted = ""
        elif r.prior_admissions == "0":
            crude = adjusted = "1.00 (reference)"
        else:
            crude = or_text(r.crude_OR, r.crude_ci_low, r.crude_ci_high)
            adjusted = or_text(r.adjusted_OR, r.adjusted_ci_low, r.adjusted_ci_high)
        rows.append({"Prior-year hospital admissions": LABEL[r.prior_admissions],
                     "Early readmissions / total encounters": f"{fmt_int(r.events)} / {fmt_int(r.n)}",
                     "Rate (%)": fmt_num(100 * r.rate),
                     "Crude OR (95% CI)": crude,
                     "Age-adjusted OR (95% CI)": adjusted})
    formatted = pd.DataFrame(rows)
    numbers = table.drop(columns=["ci_low", "ci_high"])
    files = save_table(
        numbers, formatted, "tab04_main_table",
        "Table 4. Prior-year hospital admissions and readmission within 30 days",
        "Unit of analysis: hospital encounter (n = 99,340; 69,987 patients). Outcome: readmitted = \"<30\". "
        "Reference group: 0 prior admissions. ORs from logistic regression (statsmodels); the adjusted OR is "
        "adjusted for age in 10-year bands (variable age). 95% CI from cluster-robust standard errors by "
        "patient_nbr. ORs compare odds (not risks) and describe an observed association, not a causal effect.\n\n"
        "Source: results/main_table.csv (analysis/main_table.py).",
        ["---", "---:", "---:", "---:", "---:"])
    register(Entry(
        "Table 4", "Main results: rates, crude and age-adjusted ORs", files,
        "results/main_table.csv (analysis/main_table.py)", "99,340 encounters; denominator per group in the table",
        "Hospital quality manager; discharge team; diabetes care lead",
        "How does the 30-day readmission rate differ by prior-year admissions, after adjusting for age?",
        "Use prior-year admissions as a screening flag in discharge planning",
        "Main report", "5. Main results"))


def fig_rate_and_events(table: pd.DataFrame) -> None:
    body = table[table["prior_admissions"] != "Total"].reset_index(drop=True)
    total = table[table["prior_admissions"] == "Total"].iloc[0]
    x = np.arange(len(body))
    labels = [LABEL[g] for g in body["prior_admissions"]]
    top_rate, top_events = body["rate"].idxmax(), body["events"].idxmax()

    fig, (left, right) = plt.subplots(1, 2, figsize=(8.2, 3.9), gridspec_kw={"wspace": 0.32})
    left.bar(x, 100 * body["rate"], color=[BLUE if i == top_rate else GREY for i in x], width=0.6)
    left.errorbar(x, 100 * body["rate"], yerr=[100 * (body["rate"] - body["ci_low"]),
                                               100 * (body["ci_high"] - body["rate"])],
                  fmt="none", ecolor=INK, elinewidth=0.9, capsize=3)
    for xi, r in zip(x, body.itertuples()):
        left.text(xi, 100 * r.ci_high + 0.6, f"{fmt_num(100 * r.rate)}%\n{fmt_int(r.events)}/{fmt_int(r.n)}",
                  ha="center", va="bottom", fontsize=7.6)
    left.set_ylim(0, 100 * body["ci_high"].max() * 1.32)
    left.set_ylabel("Readmitted within 30 days (%)")
    left.set_title("A. Rate (bar = 95% CI)", fontsize=9.5, pad=18)
    left.text(0, 1.02, f"Highest: {labels[top_rate]} prior admissions · overall {fmt_num(100 * total['rate'])}%",
              transform=left.transAxes, fontsize=8, color=BLUE)
    left.yaxis.set_major_formatter(plt.FuncFormatter(pct_axis))

    right.bar(x, body["events"], color=[BLUE if i == top_events else GREY for i in x], width=0.6)
    for xi, k in zip(x, body["events"]):
        right.text(xi, k + body["events"].max() * 0.02, fmt_int(k), ha="center", va="bottom", fontsize=8)
    right.set_ylim(0, body["events"].max() * 1.18)
    right.set_ylabel("Readmissions within 30 days")
    right.set_title("B. Number of early readmissions", fontsize=9.5, pad=18)
    right.text(0, 1.02, f"Most: {labels[top_events]} prior admissions", transform=right.transAxes, fontsize=8,
               color=BLUE)
    right.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: fmt_int(v)))
    for ax in (left, right):
        ax.set_xticks(x, labels)
        ax.set_xlabel("Prior-year hospital admissions")
        ax.grid(axis="y", color=LIGHT, lw=0.6)
        ax.set_axisbelow(True)
    fig.suptitle("Figure 8. Readmission within 30 days by prior-year hospital admissions",
                 x=0.06, ha="left", fontsize=10.5, fontweight="bold", y=1.04)
    footer(fig, f"Denominator: {fmt_int(total['n'])} encounters; labels in A = readmissions / encounters of the group. "
                "Wilson 95% CI for the crude rate. The group with the highest rate (A) is not the group with the "
                "most readmissions (B).\nSource: results/main_table.csv.", y=-0.03)
    files = save_figure(fig, "fig08_rate_and_events")
    register(Entry(
        "Figure 8", "Rate and number of early readmissions by prior-year admissions", files,
        "results/main_table.csv", f"{fmt_int(total['n'])} encounters; denominator per group in the figure",
        "Hospital quality manager; discharge team",
        "Which group has the highest risk, and which group contributes the most readmissions?",
        "Prioritise post-discharge follow-up for patients with ≥3 prior admissions, without ignoring the "
        "0 group, which has the most readmissions", "Main report", "5. Main results",
        f"The rate rises from {fmt_num(100 * body['rate'].iloc[0])}% (0) to {fmt_num(100 * body['rate'].iloc[-1])}% "
        f"(≥3), but the 0 group has the most readmissions ({fmt_int(body['events'].iloc[0])}) because it is "
        "the largest group."))


def fig_forest(table: pd.DataFrame) -> None:
    body = table[table["prior_admissions"] != "Total"].reset_index(drop=True)
    n_rows = len(body)
    y = np.arange(n_rows)[::-1]
    fig, ax = plt.subplots(figsize=(7.6, 3.3))
    ax.axvline(1, color=INK, lw=0.9)
    models = [("crude", "Crude OR", CRUDE_COLOR, "o", 0.14), ("adjusted", "Age-adjusted OR", BLUE, "s", -0.14)]
    for key, name, color, marker, dy in models:
        sub = body.iloc[1:]
        ax.errorbar(sub[f"{key}_OR"], y[1:] + dy, xerr=[sub[f"{key}_OR"] - sub[f"{key}_ci_low"],
                                                       sub[f"{key}_ci_high"] - sub[f"{key}_OR"]],
                    fmt=marker, color=color, ecolor=color, elinewidth=1.2, capsize=2.5, markersize=6,
                    label=name)
    ax.plot([1], [y[0]], marker="D", color=GREY, markersize=6, linestyle="none")
    ax.text(1.04, y[0], "reference", va="center", fontsize=8, color=MUTED)
    ax.set_xscale("log")
    ticks = [1, 1.5, 2, 3, 4, 5]
    ax.set_xticks(ticks, [f"{t:g}" for t in ticks])
    ax.minorticks_off()
    ax.set_xlim(0.85, 5.2)
    ax.set_ylim(-0.6, n_rows - 0.4)
    ax.set_yticks(y, [LABEL[g] for g in body["prior_admissions"]])
    ax.tick_params(axis="y", length=0)
    ax.set_ylabel("Prior-year\nhospital admissions")
    ax.set_xlabel("Odds ratio (log scale), bar = 95% CI")
    ax.grid(axis="x", color=LIGHT, lw=0.6)
    ax.set_axisbelow(True)
    trans = blended_transform_factory(ax.transAxes, ax.transData)
    ax.text(1.03, n_rows - 0.45, "Crude OR", transform=trans, fontsize=8, color=CRUDE_COLOR, weight="bold")
    ax.text(1.33, n_rows - 0.45, "Age-adjusted OR", transform=trans, fontsize=8, color=BLUE, weight="bold")
    for yi, r in zip(y, body.itertuples()):
        if r.prior_admissions == "0":
            crude = adjusted = "1.00"
        else:
            crude = or_text(r.crude_OR, r.crude_ci_low, r.crude_ci_high)
            adjusted = or_text(r.adjusted_OR, r.adjusted_ci_low, r.adjusted_ci_high)
        ax.text(1.03, yi, crude, transform=trans, va="center", fontsize=8)
        ax.text(1.33, yi, adjusted, transform=trans, va="center", fontsize=8)
    ax.legend(loc="upper right", frameon=False, fontsize=8)
    ax.set_title("Figure 9. Crude and age-adjusted odds ratios of readmission within 30 days", pad=10)
    footer(fig, "Logistic regression, reference 0 prior admissions; adjusted for age (10-year bands); 95% CI "
                "clustered by patient_nbr; n = 99,340 encounters. OR > 1: higher odds of early readmission than "
                "the 0 group.\nThis is an observed association, not a causal effect. Source: results/main_table.csv.",
           y=-0.03)
    files = save_figure(fig, "fig09_forest_plot")
    adj = body.iloc[-1]
    register(Entry(
        "Figure 9", "Forest plot of crude and age-adjusted ORs", files, "results/main_table.csv",
        "99,340 encounters (69,987 patient clusters)",
        "Diabetes care lead; hospital quality manager",
        "How strong is the association after adjusting for age?",
        "Include prior-year admissions in the risk-screening criteria at discharge",
        "Main report", "5. Main results",
        f"After adjusting for age, encounters with ≥3 prior-year admissions have {fmt_num(adj['adjusted_OR'])} "
        f"times the odds of early readmission of the 0 group (95% CI {fmt_num(adj['adjusted_ci_low'])}–"
        f"{fmt_num(adj['adjusted_ci_high'])}). Crude and adjusted ORs are almost identical: age does not "
        "explain the association. This is an observed association."))


def run() -> None:
    print("Section 5 — main results")
    table = load()
    table_main(table)
    fig_rate_and_events(table)
    fig_forest(table)
