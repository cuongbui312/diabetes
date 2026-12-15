"""
Section 4: OLAP on the star schema (data/warehouse.duckdb).

  Figure 5   fig05_star_schema       simplified star schema; grain of fact_encounter
  Figure 6   fig06_olap_rollup       Roll-up   : rate by discharge group
  Figure 7   fig07_olap_drilldown    Drill-down: 'Other hospital / rehab' by detailed destination
  Figure A1  figA1_olap_slice        Slice     : HbA1c measured vs not, primary circulatory diagnosis
  Figure A2  figA2_olap_dice         Dice      : age group x admission source, emergency admissions
  Figure A3  figA3_olap_drug_class   Pivot via bridge: rate by drug class

The queries below follow pipeline/sql/olap_examples.sql (same joins and filters) but
also return the number of readmissions, so rates get a 95% CI. The original queries are
run too, and their results are compared with ours (check()).
All rates are descriptive and unadjusted.
"""
import textwrap

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

from vizkit import (BLUE, GREY, INK, LIGHT, MUTED, Entry, check, fmt_int, fmt_pct, footer, note,
                    pct_axis, register, save_data, save_figure)
from common import ROOT, WAREHOUSE_PATH, wilson_ci

SQL_FILE = ROOT / "pipeline" / "sql" / "olap_examples.sql"

SOURCE_ORDER = ["Emergency room", "Referral", "Transfer", "Other / unknown"]
AGE_ORDER = ["<40", "40-59", "60-79", "80+"]
DRUG_LABEL = {"Biguanide": "Biguanide (metformin)", "Combination": "Combination (fixed-dose)"}
DRILL_PARENT = "Other hospital / rehab"
RATE_AXIS = "30-day readmission rate (%), bar = 95% CI (Wilson)"


def connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(WAREHOUSE_PATH), read_only=True)


def q(con, sql: str) -> pd.DataFrame:
    return con.sql(sql).df()


def add_rate(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["rate"] = df["readmitted"] / df["encounters"]
    df["ci_low"], df["ci_high"] = wilson_ci(df["readmitted"], df["encounters"])
    return df


def original_queries(con) -> dict[str, pd.DataFrame]:
    """Run every query of pipeline/sql/olap_examples.sql, keyed by its first word."""
    out = {}
    for block in SQL_FILE.read_text().split("-- name:")[1:]:
        name, rest = block.split("\n", 1)
        sql = rest.split("\n", 1)[1].strip()
        out[name.strip().split()[0]] = q(con, sql)
    return out


def overall(con) -> tuple[int, int]:
    n, r = con.sql("SELECT COUNT(*), SUM(readmit_30) FROM fact_encounter").fetchall()[0]
    return int(n), int(r)


def compare(name: str, ours: pd.DataFrame, theirs: pd.DataFrame, keys: list[str]) -> None:
    merged = ours.merge(theirs, on=keys, suffixes=("", "_sql"))
    same_n = (merged["encounters"] == merged["encounters_sql"]).all()
    same_rate = (np.round(100 * merged["rate"], 1) == merged["readmit_30_pct"]).all()
    check(f"{name}: matches the original query in olap_examples.sql",
          same_n and same_rate and len(merged) == len(theirs),
          f"{len(merged)}/{len(theirs)} rows with the same encounters and rate")


def hbar_rates(ax, df, labels, highlight=None, ref=None, ref_label=""):
    """Horizontal bar chart of rates with 95% CI, sorted (highest at top)."""
    df = df.sort_values("rate").reset_index(drop=True)
    y = np.arange(len(df))
    colors = [BLUE if highlight is not None and highlight(r) else GREY for r in df.itertuples()]
    ax.barh(y, 100 * df["rate"], color=colors, height=0.6)
    ax.errorbar(100 * df["rate"], y, xerr=[100 * (df["rate"] - df["ci_low"]),
                                           100 * (df["ci_high"] - df["rate"])],
                fmt="none", ecolor=INK, elinewidth=0.9, capsize=2.5)
    xmax = 100 * df["ci_high"].max()
    for yi, r in zip(y, df.itertuples()):
        ax.text(100 * r.ci_high + xmax * 0.02, yi, f"{fmt_pct(r.rate)}  (n = {fmt_int(r.encounters)})",
                va="center", fontsize=8, bbox=dict(facecolor="white", edgecolor="none", pad=0.6))
    ax.set_yticks(y, [labels(r) for r in df.itertuples()])
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, xmax * 1.45)
    if ref is not None:
        ax.axvline(100 * ref, color=MUTED, lw=0.9, ls="--", zorder=0)
        ax.text(100 * ref, len(df) - 0.4, f" {ref_label}", fontsize=7.5, color=MUTED, va="bottom")
    ax.set_xlabel(RATE_AXIS)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(pct_axis))
    ax.grid(axis="x", color=LIGHT, lw=0.6)
    ax.set_axisbelow(True)
    return df


# =====================================================================================
def fig_star_schema(con) -> None:
    sizes = {t: con.sql(f"SELECT COUNT(*) FROM {t}").fetchall()[0][0] for (t,) in
             con.sql("SHOW TABLES").fetchall()}
    fig, ax = plt.subplots(figsize=(7.4, 5.2))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 8.6)
    ax.axis("off")

    def table(x, y, w, h, name, lines, used=True, fact=False):
        edge = BLUE if used else GREY
        face = "#E5F1F8" if fact else ("white" if used else "#F4F4F4")
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.1",
                                    facecolor=face, edgecolor=edge, linewidth=1.6 if fact else 1))
        ax.text(x + 0.12, y + h - 0.12, name, fontsize=7.6, weight="bold", va="top",
                color=INK if used else MUTED)
        ax.text(x + 0.12, y + h - 0.42, f"{fmt_int(sizes[name])} rows", fontsize=6.6, va="top", color=MUTED)
        ax.text(x + 0.12, y + h - 0.72, "\n".join(lines), fontsize=6.6, va="top",
                color=INK if used else MUTED, linespacing=1.35)
        return (x, y, w, h)

    def link(a, b):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=GREY, lw=0.9, zorder=0)

    fact = table(3.95, 2.5, 4.1, 3.6, "fact_encounter",
                 ["GRAIN: 1 row = 1 hospital encounter", "", "foreign keys: patient_key,",
                  "  admission_key, discharge_key,", "  diagnosis_key, specialty_key",
                  "measures: readmit_30 (outcome),", "  number_inpatient, …",
                  "encounter attributes: a1c_result, …"], fact=True)
    pat = table(0.1, 5.8, 3.3, 1.7, "dim_patient", ["age_group → Dice", "patient_nbr, race, gender"])
    adm = table(0.1, 3.5, 3.3, 1.75, "dim_admission",
                ["admission_type_group", "  → Dice (filter)", "admission_source_group → Dice"])
    spe = table(0.1, 1.2, 3.3, 1.5, "dim_specialty", ["medical_specialty", "(not used in the 5 queries)"],
                used=False)
    dis = table(8.6, 5.8, 3.3, 1.7, "dim_discharge",
                ["discharge_group → Roll-up", "discharge_disposition", "  → Drill-down"])
    dia = table(8.6, 3.5, 3.3, 1.75, "dim_diagnosis",
                ["diag_group → Slice", "(primary diagnosis, diag_1)", "icd9_code"])
    bmed = table(3.95, 0.15, 4.1, 1.55, "bridge_encounter_medication",
                 ["1 row = 1 drug given in 1 encounter", "→ class: DISTINCT encounter × class"])
    med = table(8.6, 0.4, 3.3, 1.5, "dim_medication", ["drug_class → drug class", "drug"])
    bdia = table(3.95, 6.85, 4.1, 1.35, "bridge_encounter_diagnosis",
                 ["diagnosis positions 1–3", "(not used in the 5 queries)"], used=False)
    fx, fy, fw, fh = fact
    link((pat[0] + pat[2], pat[1] + pat[3] / 2), (fx, fy + fh - 0.4))
    link((adm[0] + adm[2], adm[1] + adm[3] / 2), (fx, fy + fh / 2))
    link((spe[0] + spe[2], spe[1] + spe[3] / 2), (fx, fy + 0.4))
    link((dis[0], dis[1] + dis[3] / 2), (fx + fw, fy + fh - 0.4))
    link((dia[0], dia[1] + dia[3] / 2), (fx + fw, fy + fh / 2))
    link((fx + fw / 2, fy), (bmed[0] + bmed[2] / 2, bmed[1] + bmed[3]))
    link((bmed[0] + bmed[2], bmed[1] + bmed[3] / 2), (med[0], med[1] + med[3] / 2))
    link((fx + fw / 2, fy + fh), (bdia[0] + bdia[2] / 2, bdia[1]))
    ax.set_title("Figure 5. Simplified star schema (data/warehouse.duckdb)", loc="left")
    footer(fig, "Blue border: tables used by the OLAP queries of Figures 6–7 and Appendix A1–A3; grey: not used. "
                "Every dimension joins the fact table on a surrogate key.\nSource: "
                "pipeline/sql/star_schema.sql, docs/star_schema.md.", y=0.04)
    files = save_figure(fig, "fig05_star_schema")
    check("Figure 5: fact_encounter has 99,340 rows", sizes["fact_encounter"] == 99340,
          fmt_int(sizes["fact_encounter"]))
    register(Entry(
        "Figure 5", "Simplified star schema and the grain of fact_encounter", files,
        "data/warehouse.duckdb, docs/star_schema.md", f"{fmt_int(sizes['fact_encounter'])} encounters in the fact table",
        "Lecturer, data team", "How is the data organised for OLAP queries?",
        "Understand which tables take part in each query", "Main report", "4. OLAP"))


def fig_rollup(con, base_rate: float) -> pd.DataFrame:
    df = add_rate(q(con, """
        SELECT d.discharge_group, COUNT(*) AS encounters, SUM(f.readmit_30) AS readmitted
        FROM fact_encounter f JOIN dim_discharge d USING (discharge_key)
        GROUP BY d.discharge_group"""))
    compare("Figure 6 (Roll-up)", df, ORIG["Roll-up"], ["discharge_group"])
    check("Figure 6: encounters across groups = rows of the fact table", df["encounters"].sum() == N_ALL,
          fmt_int(df["encounters"].sum()))
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    hbar_rates(ax, df, lambda r: r.discharge_group, highlight=lambda r: r.discharge_group == DRILL_PARENT,
               ref=base_rate, ref_label=f"overall: {fmt_pct(base_rate)}")
    ax.set_title("Figure 6. Roll-up: 30-day readmission rate by discharge group", pad=14)
    footer(fig, f"Denominator: {fmt_int(N_ALL)} encounters (fact_encounter); n = encounters in each group. "
                "Descriptive, unadjusted rates. The blue group is opened in Figure 7.", y=-0.03)
    files = save_figure(fig, "fig06_olap_rollup")
    files.append(save_data(df, "fig06_olap_rollup_data"))
    register(Entry(
        "Figure 6", "Roll-up: 30-day readmission rate by discharge group", files,
        "fact_encounter ⋈ dim_discharge (Roll-up query)", f"{fmt_int(N_ALL)} encounters; n per group in the figure",
        "Hospital quality manager", "Which discharge group has the highest 30-day readmission rate?",
        "Select discharges to another hospital / rehab for a review of care-transition plans",
        "Main report", "4. OLAP",
        "Descriptive and unadjusted: differences between groups may reflect different patients."))
    return df


def fig_drilldown(con, rollup: pd.DataFrame) -> None:
    df = add_rate(q(con, f"""
        SELECT d.discharge_disposition_id, d.discharge_disposition,
               COUNT(*) AS encounters, SUM(f.readmit_30) AS readmitted
        FROM fact_encounter f JOIN dim_discharge d USING (discharge_key)
        WHERE d.discharge_group = '{DRILL_PARENT}'
        GROUP BY ALL"""))
    parent = rollup.set_index("discharge_group").loc[DRILL_PARENT]
    check("Figure 7: detailed encounters add up to the Roll-up parent group",
          df["encounters"].sum() == parent["encounters"],
          f"{fmt_int(df['encounters'].sum())} = {fmt_int(parent['encounters'])}")
    check("Figure 7: detailed readmissions add up to the parent group",
          df["readmitted"].sum() == parent["readmitted"], fmt_int(df["readmitted"].sum()))
    top8 = ORIG["Drill-down"]
    in_top8 = (top8["discharge_group"] == DRILL_PARENT).sum()
    note("Figure 7: original Drill-down query (LIMIT 8 by encounters over all data)",
         f"only {in_top8}/{len(df)} destinations of '{DRILL_PARENT}'; the figure uses a new query "
         "filtered on the parent group to get every destination")
    fig, ax = plt.subplots(figsize=(7.4, 0.42 * len(df) + 1.4))

    def lab(r):
        return "\n".join(textwrap.wrap(f"{r.discharge_disposition_id} – {r.discharge_disposition.rstrip('.')}", 44))
    hbar_rates(ax, df, lab, ref=parent["rate"], ref_label=f"whole group: {fmt_pct(parent['rate'])}")
    ax.tick_params(axis="y", labelsize=7.4)
    ax.set_title("Figure 7. Drill-down: 'Other hospital / rehab' by detailed discharge destination", pad=14)
    footer(fig, f"Denominator: {fmt_int(parent['encounters'])} encounters in the parent group (matches Figure 6). "
                "Labels keep the original discharge_disposition (code – description). Small groups have wide "
                "CIs; descriptive, unadjusted.", y=-0.01)
    files = save_figure(fig, "fig07_olap_drilldown")
    files.append(save_data(df, "fig07_olap_drilldown_data"))
    register(Entry(
        "Figure 7", "Drill-down: 'Other hospital / rehab' by detailed discharge destination", files,
        "fact_encounter ⋈ dim_discharge, filtered on discharge_group (new query, viz/fig_olap.py)",
        f"{fmt_int(parent['encounters'])} encounters (parent group)",
        "Hospital quality manager; discharge team",
        "Within the high-rate group, which destinations contribute most?",
        "Select transfers to rehab facilities and short-term hospitals (largest volumes) for a review of "
        "hand-over procedures", "Main report", "4. OLAP",
        "The original Drill-down query takes the 8 largest destinations over all data, not filtered on "
        "the parent group; this figure uses a query filtered on the parent group."))


def fig_slice(con) -> None:
    df = add_rate(q(con, """
        SELECT CASE WHEN f.a1c_result = 'Not measured' THEN 'Not measured' ELSE 'Measured' END AS hba1c,
               COUNT(*) AS encounters, SUM(f.readmit_30) AS readmitted
        FROM fact_encounter f JOIN dim_diagnosis g USING (diagnosis_key)
        WHERE g.diag_group = 'Circulatory'
        GROUP BY 1"""))
    compare("Figure A1 (Slice)", df, ORIG["Slice"], ["hba1c"])
    df["label"] = df["hba1c"].map({"Measured": "HbA1c measured", "Not measured": "HbA1c not measured"})
    df = df.sort_values("hba1c")
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    x = np.arange(len(df))
    ax.bar(x, 100 * df["rate"], color=[BLUE, GREY], width=0.55)
    ax.errorbar(x, 100 * df["rate"], yerr=[100 * (df["rate"] - df["ci_low"]), 100 * (df["ci_high"] - df["rate"])],
                fmt="none", ecolor=INK, elinewidth=0.9, capsize=3)
    for xi, r in zip(x, df.itertuples()):
        ax.text(xi, 100 * r.ci_high + 0.4,
                f"{fmt_pct(r.rate)}\n{fmt_int(r.readmitted)} / {fmt_int(r.encounters)} encounters",
                ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x, df["label"])
    ax.set_ylim(0, 100 * df["ci_high"].max() * 1.35)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(pct_axis))
    ax.set_ylabel("Readmitted within 30 days (%)")
    ax.grid(axis="y", color=LIGHT, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title("Figure A1. Slice: HbA1c testing in encounters\nwith a primary circulatory diagnosis")
    footer(fig, f"Denominator: {fmt_int(df['encounters'].sum())} encounters with diag_1 in the Circulatory group. "
                "Bar = 95% CI (Wilson). Descriptive, unadjusted.", y=-0.02)
    files = save_figure(fig, "figA1_olap_slice")
    files.append(save_data(df, "figA1_olap_slice_data"))
    register(Entry(
        "Figure A1", "Slice: readmission by HbA1c measured or not, primary circulatory diagnosis", files,
        "fact_encounter ⋈ dim_diagnosis (Slice query)", f"{fmt_int(df['encounters'].sum())} encounters",
        "Diabetes care lead", "Within circulatory diagnoses, does the rate differ by HbA1c testing?",
        "Select circulatory encounters without an HbA1c test for a review of testing practice",
        "Appendix", "4. OLAP"))


def fig_dice(con) -> None:
    df = add_rate(q(con, """
        SELECT p.age_group, a.admission_source_group, COUNT(*) AS encounters, SUM(f.readmit_30) AS readmitted
        FROM fact_encounter f
        JOIN dim_patient p USING (patient_key)
        JOIN dim_admission a USING (admission_key)
        WHERE a.admission_type_group = 'Emergency'
        GROUP BY ALL"""))
    compare("Figure A2 (Dice)", df, ORIG["Dice"], ["age_group", "admission_source_group"])
    grid = df.pivot(index="age_group", columns="admission_source_group").reindex(index=AGE_ORDER)
    rate = grid["rate"].reindex(columns=SOURCE_ORDER)
    n = grid["encounters"].reindex(columns=SOURCE_ORDER)
    empty = int(n.isna().sum().sum())
    values = rate.to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(6.6, 3.9))
    im = ax.imshow(np.ma.masked_invalid(100 * values), cmap="Blues", vmin=0,
                   vmax=100 * np.nanmax(values) * 1.1, aspect="auto")
    for i in range(len(AGE_ORDER)):
        for j in range(len(SOURCE_ORDER)):
            if pd.isna(n.iat[i, j]):
                ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, facecolor="white", edgecolor=GREY,
                                           hatch="///", lw=0))
                ax.text(j, i, "no\nencounters", ha="center", va="center", fontsize=7.5, color=MUTED)
            else:
                dark = values[i, j] > 0.6 * np.nanmax(values)
                ax.text(j, i, f"{fmt_pct(values[i, j])}\nn = {fmt_int(n.iat[i, j])}", ha="center",
                        va="center", fontsize=8, color="white" if dark else INK)
    ax.set_xticks(range(len(SOURCE_ORDER)), SOURCE_ORDER)
    ax.set_yticks(range(len(AGE_ORDER)), [f"{a} years" for a in AGE_ORDER])
    ax.set_xlabel("Admission source (admission_source_group)")
    ax.set_ylabel("Age group")
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    ax.set_xticks(np.arange(-0.5, len(SOURCE_ORDER)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(AGE_ORDER)), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    cbar = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.02)
    cbar.set_label("Readmitted within 30 days (%)")
    cbar.outline.set_visible(False)
    ax.set_title("Figure A2. Dice: age group × admission source, emergency admissions only")
    footer(fig, f"Denominator: {fmt_int(df['encounters'].sum())} encounters with admission_type_group = Emergency. "
                "Hatched cell = no encounters (different from a 0% rate). Descriptive, unadjusted; cells with "
                "small n are unstable.", y=-0.01)
    files = save_figure(fig, "figA2_olap_dice")
    files.append(save_data(df, "figA2_olap_dice_data"))
    note("Figure A2: cells without data", f"{empty} empty cells / {rate.size}; cells with a 0% rate: "
         f"{int((rate == 0).sum().sum())}")
    register(Entry(
        "Figure A2", "Dice: age group × admission source (emergency admissions)", files,
        "fact_encounter ⋈ dim_patient ⋈ dim_admission (Dice query)",
        f"{fmt_int(df['encounters'].sum())} emergency encounters; n per cell in the figure",
        "Hospital quality manager; emergency department",
        "Which age × admission-source combination has a high rate among emergency admissions?",
        "Select emergency encounters in high-rate cells with enough n for review", "Appendix", "4. OLAP"))


def fig_drug_class(con, base_rate: float) -> None:
    pairs = con.sql("""SELECT COUNT(*) AS rows_, COUNT(DISTINCT (b.encounter_id, m.drug_class)) AS pairs
                       FROM bridge_encounter_medication b JOIN dim_medication m USING (medication_key)"""
                    ).fetchall()[0]
    df = add_rate(q(con, """
        WITH encounter_class AS (
            SELECT DISTINCT b.encounter_id, m.drug_class
            FROM bridge_encounter_medication b JOIN dim_medication m USING (medication_key))
        SELECT c.drug_class, COUNT(*) AS encounters, COUNT(DISTINCT c.encounter_id) AS distinct_enc,
               SUM(f.readmit_30) AS readmitted
        FROM encounter_class c JOIN fact_encounter f USING (encounter_id)
        GROUP BY c.drug_class"""))
    compare("Figure A3 (drug class)", df, ORIG["Pivot"], ["drug_class"])
    check("Figure A3: each encounter–class pair counted once", (df["encounters"] == df["distinct_enc"]).all(),
          f"{fmt_int(pairs[0])} bridge rows (encounter × drug) → {fmt_int(pairs[1])} encounter × class pairs")
    any_drug = con.sql("SELECT COUNT(DISTINCT encounter_id) FROM bridge_encounter_medication").fetchall()[0][0]
    fig, ax = plt.subplots(figsize=(7.0, 3.3))
    d = df.sort_values("rate").reset_index(drop=True)
    y = np.arange(len(d))
    ax.errorbar(100 * d["rate"], y, xerr=[100 * (d["rate"] - d["ci_low"]), 100 * (d["ci_high"] - d["rate"])],
                fmt="o", color=BLUE, ecolor=INK, elinewidth=0.9, capsize=2.5, markersize=6)
    for yi, r in zip(y, d.itertuples()):
        ax.text(100 * r.ci_high + 0.4, yi, f"{fmt_pct(r.rate)}  (n = {fmt_int(r.encounters)})", va="center",
                fontsize=8, bbox=dict(facecolor="white", edgecolor="none", pad=0.6))
    ax.set_yticks(y, [DRUG_LABEL.get(c, c) for c in d["drug_class"]])
    ax.tick_params(axis="y", length=0)
    ax.axvline(100 * base_rate, color=MUTED, lw=0.9, ls="--", zorder=0)
    ax.text(100 * base_rate, len(d) - 0.55, f" overall: {fmt_pct(base_rate)}", fontsize=7.5, color=MUTED)
    ax.set_xlim(100 * d["ci_low"].min() - 2, 100 * d["ci_high"].max() + 9)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(pct_axis))
    ax.set_xlabel(RATE_AXIS)
    ax.grid(axis="x", color=LIGHT, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title("Figure A3. 30-day readmission rate by diabetes drug class (via bridge table)", pad=20)
    footer(fig, f"n = encounters given at least one drug of the class (each encounter–class pair counted once). An "
                f"encounter can be in several classes: total n = {fmt_int(df['encounters'].sum())} > "
                f"{fmt_int(any_drug)} encounters given any diabetes drug.\nDescriptive, unadjusted.", y=-0.02)
    files = save_figure(fig, "figA3_olap_drug_class")
    files.append(save_data(df, "figA3_olap_drug_class_data"))
    register(Entry(
        "Figure A3", "30-day readmission rate by drug class (via bridge table)", files,
        "bridge_encounter_medication ⋈ dim_medication ⋈ fact_encounter (Pivot query)",
        f"n per class; {fmt_int(any_drug)} encounters given a diabetes drug",
        "Diabetes care lead; clinical pharmacist", "Which drug classes go with higher 30-day readmission?",
        "Select insulin-treated encounters for a review of discharge medication instructions",
        "Appendix", "4. OLAP",
        "An encounter can be in several drug classes; the classes overlap. Differences reflect how sick "
        "patients are, not the effect of the drugs."))


def run() -> None:
    global ORIG, N_ALL
    print("Section 4 — OLAP")
    con = connect()
    ORIG = original_queries(con)
    N_ALL, events = overall(con)
    base_rate = events / N_ALL
    fig_star_schema(con)
    rollup = fig_rollup(con, base_rate)
    fig_drilldown(con, rollup)
    fig_slice(con)
    fig_dice(con)
    fig_drug_class(con, base_rate)
    con.close()


ORIG: dict[str, pd.DataFrame] = {}
N_ALL = 0
