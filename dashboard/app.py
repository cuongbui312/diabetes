"""
Dashboard (Pair C): prior-year hospital admissions and 30-day readmission in
patients with diabetes.

Research question: among patients with diabetes admitted to hospital, is the number
of inpatient admissions in the previous 12 months associated with readmission within
30 days of discharge?

Four tabs. Each states its user, the question it answers and the decision it supports.

Tab 1 "Main result"
    User     : diabetes care lead, discharge team / clinicians
    Question : how much higher is 30-day readmission for patients with 1, 2, >=3
               admissions in the previous year, before and after adjusting for age?
    Decision : whether prior-year admissions should be a flag for extra discharge
               follow-up (e.g. transition-nurse call)
    Source   : results/main_table.csv (analysis/main_table.py); no model is refitted here.

Tab 2 "Explore by group"  (descriptive OLAP on the star schema, unadjusted)
    User     : hospital quality manager
    Question : does the gradient by prior admissions hold in a given group of patients
               (slice / dice), and where in the hospital are early readmissions
               concentrated (roll-up / drill-down)?
    Decision : which units / discharge pathways to look at first

Tab 3 "OLAP queries"  (the example queries of pipeline/sql/olap_examples.sql, run live)
    User     : quality manager, diabetes care lead, clinical pharmacist (one per query)
    Question : the question of each query: roll-up, drill-down, slice, dice, pivot via the bridge table
    Decision : the decision of each query (shown above it), e.g. which discharge pathway to review first
    Source   : SQL text and results straight from data/warehouse.duckdb (read-only)

Tab 4 "Data quality"
    User     : quality manager, analysts reading the results
    Question : how good is the raw data before processing (missing values, 'unknown' codes, tests
               not done, repeated patients), how many encounters were removed and why, and how
               complete are the fields?
    Decision : whether the data are fit for this question; which fields to read with care

Reads  : data/warehouse.duckdb (read-only), results/main_table.csv, pipeline/sql/olap_examples.sql,
         docs/quality/*.csv,
         viz/tables/fig01_*.csv and fig02_*.csv (raw-data assessment, viz/fig_data_quality.py)
Run    : streamlit run dashboard/app.py
"""
import re
import subprocess
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT / "pipeline"
sys.path.insert(0, str(PIPELINE_DIR))
from common import WAREHOUSE_PATH, wilson_ci  # noqa: E402

MAIN_TABLE = ROOT / "results" / "main_table.csv"
QUALITY_DIR = ROOT / "docs" / "quality"
OLAP_SQL = PIPELINE_DIR / "sql" / "olap_examples.sql"   # example OLAP queries (also run by step 05)
VIZ_TABLES = ROOT / "viz" / "tables"          # numbers behind the report figures (raw-data assessment)
# Fallback if the warehouse is missing (data/ is normally committed to git)
BUILD_STEPS = ["00_download.py", "02_integrate.py", "03_clean.py", "05_load_star.py"]

# Okabe-Ito: blue highlights, grey is context
BLUE, GREY, INK, MUTED, LIGHT = "#0072B2", "#9A9A9A", "#222222", "#555555", "#EEEEEE"
ORANGE = "#E69F00"

# Raw-data assessment (same groups and labels as report Figure 1)
RAW_KINDS = {  # kind in fig01 data -> (panel title, colour)
    "Missing value (marked '?')": ("Missing value (marked '?')", BLUE),
    "Administrative 'unknown' code": ("Administrative 'unknown' code", ORANGE),
    "Test not done (value 'None')": ("Test not done (value 'None')", GREY),
}
RAW_LABELS = {
    "weight": "weight (body weight)", "medical_specialty": "medical_specialty (admitting specialty)",
    "payer_code": "payer_code (payer)", "race": "race", "diag_3": "diag_3 (secondary diagnosis 2)",
    "diag_2": "diag_2 (secondary diagnosis 1)", "diag_1": "diag_1 (primary diagnosis)",
    "admission_type_id": "admission_type_id (admission type)",
    "admission_source_id": "admission_source_id (admission source)",
    "discharge_disposition_id": "discharge_disposition_id (discharge destination)", "gender": "gender (sex)",
    "max_glu_serum": "max_glu_serum (max serum glucose)", "A1Cresult": "A1Cresult (HbA1c)",
}

# OLAP query tab: operation (first word of the query name) -> (user, question, decision)
OLAP_PURPOSE = {
    "Roll-up": ("Hospital quality manager.",
                "Which discharge destinations have the highest 30-day readmission rate?",
                "Which discharge pathway to review first for care transitions."),
    "Drill-down": ("Hospital quality manager; discharge team.",
                   "Inside the discharge groups, which detailed destinations carry the most encounters, "
                   "and at what rate?",
                   "Which detailed destination (e.g. rehab facility) to target in the hand-over review."),
    "Slice": ("Diabetes care lead; hospital quality manager.",
              "Within one diagnosis group (primary circulatory), is readmission lower when HbA1c was measured?",
              "Whether HbA1c testing in this group deserves a closer look (descriptive only)."),
    "Dice": ("Diabetes care lead; hospital quality manager.",
             "Among emergency admissions, how does readmission vary by age group and admission source?",
             "Which age group and admission route to watch among emergency admissions."),
    "Pivot": ("Diabetes care lead; clinical pharmacist.",
              "How does 30-day readmission differ between encounters given each diabetes drug class?",
              "Which drug-class groups of patients need closer follow-up (reflects case mix, "
              "not the effect of the drug)."),
}

GROUP_ORDER = ["0", "1", "2", "≥3"]
PRIOR_GROUP = """CASE WHEN f.number_inpatient = 0 THEN '0'
                      WHEN f.number_inpatient = 1 THEN '1'
                      WHEN f.number_inpatient = 2 THEN '2'
                      ELSE '≥3' END"""

BASE_QUERY = """
    FROM fact_encounter f
    JOIN dim_patient   p USING (patient_key)
    JOIN dim_admission a USING (admission_key)
    JOIN dim_discharge d USING (discharge_key)
    JOIN dim_specialty s USING (specialty_key)
    JOIN dim_diagnosis g USING (diagnosis_key)
"""

# Filters (slice / dice): label -> column
FILTERS = {
    "Age group": "p.age_group",
    "Admission type": "a.admission_type_group",
    "Admission source": "a.admission_source_group",
    "Discharge destination": "d.discharge_group",
    "Primary diagnosis": "g.diag_group",
    "Specialty": "s.specialty_group",
}
# Roll-up level -> drill-down level
HIERARCHIES = {
    "Discharge destination": ("d.discharge_group", "d.discharge_disposition"),
    "Admission source": ("a.admission_source_group", "a.admission_source"),
    "Admission type": ("a.admission_type_group", "a.admission_type"),
    "Specialty": ("s.specialty_group", "s.medical_specialty"),
    "Primary diagnosis": ("g.diag_group", "g.icd9_code"),
    "Age group": ("p.age_group", "p.age_band"),
}


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="Building the data warehouse (first start only) ...")
def build_warehouse_if_missing() -> None:
    if WAREHOUSE_PATH.exists():
        return
    for step in BUILD_STEPS:
        subprocess.run([sys.executable, str(PIPELINE_DIR / step)], check=True, cwd=ROOT)


@st.cache_resource
def connect() -> duckdb.DuckDBPyConnection:
    build_warehouse_if_missing()
    return duckdb.connect(str(WAREHOUSE_PATH), read_only=True)


@st.cache_data
def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    # A cursor per query: Streamlit threads must not share one result set
    return connect().cursor().sql(sql, params=list(params)).df()


@st.cache_data
def options(column: str) -> list[str]:
    return query(f"SELECT DISTINCT {column} AS v {BASE_QUERY} WHERE {column} IS NOT NULL ORDER BY 1")["v"].tolist()


def where_clause(selected: dict[str, list[str]], extra: list[str] | None = None) -> tuple[str, tuple]:
    conditions, params = list(extra or []), []
    for label, values in selected.items():
        if values:
            conditions.append(f"list_contains(?, {FILTERS[label]})")
            params.append(values)
    return ("WHERE " + " AND ".join(conditions)) if conditions else "", tuple(params)


def add_rate(table: pd.DataFrame) -> pd.DataFrame:
    table["rate"] = table["events"] / table["n"]
    table["ci_low"], table["ci_high"] = wilson_ci(table["events"], table["n"])
    return table


# ---------------------------------------------------------------------------
# Formatting and chart helpers
# ---------------------------------------------------------------------------
def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def or_text(value, low, high) -> str:
    if pd.isna(low):
        return "1.00 (reference)"
    return f"{value:.2f} ({low:.2f}–{high:.2f})"


def purpose(user: str, question: str, decision: str) -> None:
    """The user · question · decision box shown above every view."""
    st.info(f"**User:** {user}  \n**Question:** {question}  \n**Decision supported:** {decision}")


def rate_chart(df: pd.DataFrame, label_col: str, highlight: str | None, ref_rate: float | None,
               ref_label: str, x_title: str = "30-day readmission rate (%) with 95% CI") -> go.Figure:
    """Horizontal bars of rates with Wilson CIs; one bar in blue, the rest grey; direct labels."""
    colors = [BLUE if v == highlight else GREY for v in df[label_col]]
    text = [f"{pct(r)}  (n = {n:,})" for r, n in zip(df["rate"], df["n"])]
    fig = go.Figure(go.Bar(
        x=100 * df["rate"], y=df[label_col].astype(str), orientation="h", marker_color=colors,
        error_x={"type": "data", "symmetric": False, "color": INK, "thickness": 1.2, "width": 4,
                 "array": 100 * (df["ci_high"] - df["rate"]), "arrayminus": 100 * (df["rate"] - df["ci_low"])},
        customdata=np.stack([df["events"], df["n"], 100 * df["ci_low"], 100 * df["ci_high"]], axis=1),
        hovertemplate="<b>%{y}</b><br>%{x:.1f}% (95% CI %{customdata[2]:.1f}–%{customdata[3]:.1f}%)"
                      "<br>%{customdata[0]:,.0f} early readmissions / %{customdata[1]:,.0f} encounters"
                      "<extra></extra>"))
    # Direct labels start just after the upper CI limit, so they never sit on the CI line
    fig.add_trace(go.Scatter(
        x=100 * df["ci_high"], y=df[label_col].astype(str), mode="text", text=["  " + s for s in text],
        textposition="middle right", textfont={"color": INK, "size": 12}, hoverinfo="skip", cliponaxis=False))
    if ref_rate is not None:
        fig.add_vline(x=100 * ref_rate, line_dash="dash", line_color=MUTED, line_width=1, layer="below",
                      annotation_text=f"{ref_label}: {pct(ref_rate)}", annotation_position="top",
                      annotation_font_color=MUTED)
    xmax = 100 * df["ci_high"].max() * 1.45
    fig.update_layout(height=max(260, 46 * len(df) + 110), margin={"l": 10, "r": 30, "t": 40, "b": 50},
                      plot_bgcolor="white", showlegend=False, xaxis_title=x_title,
                      xaxis={"range": [0, xmax], "gridcolor": LIGHT, "ticksuffix": "%"},
                      yaxis={"autorange": "reversed", "automargin": True})
    return fig


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Prior admissions and 30-day readmission", layout="wide")
st.title("Prior-year hospital admissions and 30-day readmission in patients with diabetes")
st.caption("Diabetes 130-US Hospitals 1999–2008 (UCI #296). Cleaned sample: 99,340 encounters; "
           "encounters ending in death or hospice are excluded because they cannot be readmitted. "
           "Early readmission = readmitted within 30 days of discharge.")

# ===========================================================================
# Tab 1 — main result
# ===========================================================================
def main_result() -> None:
    purpose("Diabetes care lead; discharge team and clinicians.",
            "How much higher is the 30-day readmission rate for patients admitted 1, 2 or ≥3 times "
            "in the previous 12 months, before and after adjusting for age?",
            "Whether the number of prior-year admissions should flag a patient for extra discharge "
            "follow-up.")

    if not MAIN_TABLE.exists():
        st.error("results/main_table.csv not found. Run `python analysis/main_table.py` first.")
        return
    mt = pd.read_csv(MAIN_TABLE, dtype={"prior_admissions": str})
    total = mt[mt["prior_admissions"] == "Total"].iloc[0]
    groups = mt[mt["prior_admissions"] != "Total"].copy()
    groups = add_rate(groups)
    top = groups.iloc[-1]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Encounters", f"{int(total['n']):,}")
    c2.metric("Early readmissions", f"{int(total['events']):,}", help="Readmitted within 30 days")
    c3.metric("Overall rate", pct(total["rate"]))
    c4.metric("Age-adjusted OR, ≥3 vs 0", f"{top['adjusted_OR']:.2f}",
              help=f"95% CI {top['adjusted_ci_low']:.2f}–{top['adjusted_ci_high']:.2f}")

    left, right = st.columns(2)
    with left:
        st.subheader("Readmission rate by prior-year admissions")
        groups["label"] = groups["prior_admissions"] + " prior admissions"
        st.plotly_chart(rate_chart(groups, "label", "≥3 prior admissions", total["rate"], "overall"),
                        width="stretch")
        st.caption("Bars = observed rate; lines = 95% Wilson CI. n = encounters in the group.")
    with right:
        st.subheader("Odds ratios vs no prior admission (log scale)")
        fig = go.Figure()
        y = groups["prior_admissions"] + " vs 0"
        for kind, color, symbol, dy in [("crude", GREY, "circle", -0.12), ("adjusted", BLUE, "square", 0.12)]:
            est, lo, hi = groups[f"{kind}_OR"], groups[f"{kind}_ci_low"], groups[f"{kind}_ci_high"]
            fig.add_trace(go.Scatter(
                x=est, y=np.arange(len(groups)) + dy, mode="markers",
                name="Crude" if kind == "crude" else "Age-adjusted",
                marker={"color": color, "symbol": symbol, "size": 11},
                error_x={"type": "data", "symmetric": False, "color": color, "thickness": 1.5, "width": 0,
                         "array": (hi - est).fillna(0), "arrayminus": (est - lo).fillna(0)},
                customdata=np.stack([y, [or_text(e, l, h) for e, l, h in zip(est, lo, hi)]], axis=1),
                hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]}<extra></extra>"))
        fig.add_vline(x=1, line_color=MUTED, line_width=1)
        fig.update_layout(height=300, margin={"l": 10, "r": 10, "t": 40, "b": 50}, plot_bgcolor="white",
                          xaxis={"type": "log", "title": "Odds ratio (95% CI)", "gridcolor": LIGHT,
                                 "tickvals": [1, 1.5, 2, 3, 4, 5]},
                          yaxis={"tickvals": list(range(len(groups))), "ticktext": list(y),
                                 "autorange": "reversed"},
                          legend={"orientation": "h", "y": 1.12, "x": 0})
        st.plotly_chart(fig, width="stretch")
        st.caption("Grey circle = crude; blue square = adjusted for age (10-year bands). "
                   "Group 0 is the reference (OR = 1).")

    st.subheader("Main results table")
    table = pd.DataFrame({
        "Prior-year hospital admissions": mt["prior_admissions"],
        "Early readmissions / total encounters": [f"{int(e):,} / {int(n):,}" for e, n in zip(mt["events"], mt["n"])],
        "Rate (%)": [f"{100 * r:.2f}" for r in mt["rate"]],
        "Crude OR (95% CI)": ["" if g == "Total" else or_text(v, lo, hi) for g, v, lo, hi in
                              zip(mt["prior_admissions"], mt["crude_OR"], mt["crude_ci_low"], mt["crude_ci_high"])],
        "Age-adjusted OR (95% CI)": ["" if g == "Total" else or_text(v, lo, hi) for g, v, lo, hi in
                                     zip(mt["prior_admissions"], mt["adjusted_OR"], mt["adjusted_ci_low"],
                                         mt["adjusted_ci_high"])],
    })
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Logistic regression (statsmodels), all cleaned encounters; 95% CIs use cluster-robust "
               "standard errors by patient (patient_nbr), because one patient can have several "
               "encounters. These are associations, not causal effects. Source: results/main_table.csv "
               "(analysis/main_table.py).")

# ===========================================================================
# Tab 2 — explore by group (OLAP, descriptive)
# ===========================================================================
def explore() -> None:
    purpose("Hospital quality manager.",
            "Does the rise in readmission with prior admissions hold in a chosen group of patients, "
            "and where in the hospital are early readmissions concentrated?",
            "Which units, admission routes or discharge pathways to review first.")
    st.caption("Descriptive, unadjusted rates from the star schema (data/warehouse.duckdb). "
               "Filters apply to everything on this tab; empty = all values.")

    cols = st.columns(3)
    selected = {label: cols[i % 3].multiselect(label, options(column), key=f"f_{label}")
                for i, (label, column) in enumerate(FILTERS.items())}
    where, params = where_clause(selected)

    sel = query(f"SELECT COUNT(*) AS n, SUM(readmit_30) AS events {BASE_QUERY} {where}", params).iloc[0]
    if sel["n"] == 0:
        st.warning("No encounters match these filters.")
        return
    sel_rate = sel["events"] / sel["n"]
    m1, m2, m3 = st.columns(3)
    m1.metric("Encounters selected", f"{int(sel['n']):,}", f"{sel['n'] / 99340:.1%} of all", delta_color="off")
    m2.metric("Early readmissions", f"{int(sel['events']):,}")
    m3.metric("Rate in selection", pct(sel_rate))

    st.subheader("1 · Slice / dice: readmission by prior-year admissions in the selection")
    by_prior = query(f"""SELECT {PRIOR_GROUP} AS grp, COUNT(*) AS n, SUM(readmit_30) AS events
                         {BASE_QUERY} {where} GROUP BY 1""", params)
    by_prior = add_rate(by_prior.set_index("grp").reindex(GROUP_ORDER).dropna().reset_index())
    by_prior["n"] = by_prior["n"].astype(int)
    by_prior["events"] = by_prior["events"].astype(int)
    by_prior["label"] = by_prior["grp"] + " prior admissions"
    st.plotly_chart(rate_chart(by_prior, "label", "≥3 prior admissions", sel_rate, "selection"),
                    width="stretch")
    if (by_prior["n"] < 100).any():
        st.caption("Some groups have fewer than 100 encounters: their rates are unstable (wide CIs).")

    st.subheader("2 · Roll-up / drill-down: where are early readmissions?")
    d1, d2 = st.columns([1, 2])
    dimension = d1.selectbox("Dimension", list(HIERARCHIES), key="dim")
    parent_col, child_col = HIERARCHIES[dimension]
    rollup = query(f"""SELECT {parent_col} AS level, COUNT(*) AS n, SUM(readmit_30) AS events
                       {BASE_QUERY} {where} GROUP BY 1""", params)
    rollup = add_rate(rollup).sort_values("rate", ascending=False)
    parent = d2.selectbox("Drill down into", ["(none, show roll-up only)"] + rollup["level"].tolist(),
                          key="drill")
    min_n = d1.number_input("Hide levels with fewer encounters than", 0, 5000, 30, step=10)

    shown = rollup[rollup["n"] >= min_n]
    highlight = parent if parent in shown["level"].values else shown["level"].iloc[0] if len(shown) else None
    st.markdown(f"**Roll-up: {dimension.lower()} (grouped)**")
    st.plotly_chart(rate_chart(shown, "level", highlight, sel_rate, "selection"), width="stretch")

    if parent != "(none, show roll-up only)":
        w2, p2 = where_clause(selected, [f"{parent_col} = ?"])
        drill = query(f"""SELECT CAST({child_col} AS VARCHAR) AS level, COUNT(*) AS n, SUM(readmit_30) AS events
                          {BASE_QUERY} {w2} GROUP BY 1""", p2 + (parent,))
        drill = add_rate(drill).sort_values("rate", ascending=False)
        parent_row = rollup[rollup["level"] == parent].iloc[0]
        hidden = drill[drill["n"] < min_n]
        st.markdown(f"**Drill-down: '{parent}' by detailed {dimension.lower()}**")
        st.plotly_chart(rate_chart(drill[drill["n"] >= min_n], "level", None, parent_row["rate"], parent),
                        width="stretch")
        check = "matches" if drill["n"].sum() == parent_row["n"] else "DOES NOT match"
        st.caption(f"Sum check: detailed levels add up to {int(drill['n'].sum()):,} encounters, which {check} "
                   f"the parent group ({int(parent_row['n']):,}). "
                   + (f"{len(hidden)} level(s) with fewer than {min_n} encounters hidden." if len(hidden) else ""))
    st.caption("A high rate in a small group may be chance; read the CI and n before acting. "
               "Groups differ in age and case mix; these rates are not adjusted.")

# ===========================================================================
# Tab 3 — OLAP queries (pipeline/sql/olap_examples.sql, run live on the warehouse)
# ===========================================================================
@st.cache_data
def olap_queries() -> list[dict]:
    """Split olap_examples.sql into queries: name, purpose comment and SQL (same format as step 05)."""
    out = []
    for block in OLAP_SQL.read_text(encoding="utf-8").split("-- name:")[1:]:
        name, rest = block.split("\n", 1)
        note, sql = rest.split("\n", 1)
        out.append({"name": name.strip(), "note": note.replace("-- purpose:", "").strip(),
                    "sql": sql.strip().rstrip(";")})
    return out


def olap_tab() -> None:
    queries = olap_queries()
    st.caption("The example OLAP queries of the star schema (pipeline/sql/olap_examples.sql), run live on "
               "data/warehouse.duckdb (read-only). Rates are descriptive and unadjusted.")
    names = [q["name"] for q in queries]
    chosen = st.radio("Query", names, key="olap_query")
    q = queries[names.index(chosen)]
    operation = q["name"].split()[0]
    purpose(*OLAP_PURPOSE[operation])

    st.markdown("**SQL**")
    st.code(q["sql"] + ";", language="sql")
    result = query(q["sql"])
    st.markdown(f"**Result** ({len(result):,} rows)")
    st.dataframe(result.rename(columns={"encounters": "Encounters", "readmit_30_pct": "30-day readmission (%)"}),
                 hide_index=True, width="stretch")
    st.markdown("**Chart**")
    olap_chart(q["sql"], operation)
    st.caption(f"{q['note']} Same query and result as docs/olap_examples.md (pipeline/05_load_star.py). "
               "Small groups give unstable rates; read the number of encounters before acting.")


RATE_SQL = r"ROUND\(100 \* AVG\(f\.readmit_30\), 1\) AS readmit_30_pct"


def olap_chart(sql: str, operation: str) -> None:
    """Chart of one OLAP query: rate bars with Wilson 95% CIs, or a heatmap for the two-dimension dice."""
    # Same query with the count of early readmissions added, so the CI uses exact counts
    # (the query itself returns only the rounded rate)
    if not re.search(RATE_SQL, sql):
        st.caption("No chart: this query does not return a readmission rate.")
        return
    df = query(re.sub(RATE_SQL, r"\g<0>, SUM(f.readmit_30) AS events", sql))
    df = add_rate(df.rename(columns={"encounters": "n"}))
    dims = [c for c in df.columns if c not in {"n", "events", "readmit_30_pct", "rate", "ci_low", "ci_high"}]
    overall = query("SELECT AVG(readmit_30) AS r FROM fact_encounter")["r"].iloc[0]

    if operation == "Dice" and len(dims) == 2:
        rows, cols = dims
        # levels such as "<40" first, so age groups read in age order
        order = lambda values: sorted(pd.unique(values), key=lambda v: (not str(v).startswith("<"), str(v)))
        rate = df.pivot(index=rows, columns=cols, values="rate").reindex(index=order(df[rows]),
                                                                         columns=order(df[cols]))
        n = df.pivot(index=rows, columns=cols, values="n").reindex_like(rate)
        lo = df.pivot(index=rows, columns=cols, values="ci_low").reindex_like(rate)
        hi = df.pivot(index=rows, columns=cols, values="ci_high").reindex_like(rate)
        text = [[("" if pd.isna(r) else f"{100 * r:.1f}%<br>n = {int(k):,}") for r, k in zip(rr, kk)]
                for rr, kk in zip(rate.values, n.values)]
        fig = go.Figure(go.Heatmap(
            # '<' would be read as an HTML tag by plotly ("<40 years")
            z=100 * rate.values, x=[str(v).replace("<", "&lt;") for v in rate.columns],
            y=[str(v).replace("<", "&lt;") for v in rate.index], text=text,
            texttemplate="%{text}", colorscale="Blues", colorbar={"title": "%", "ticksuffix": "%"},
            customdata=np.dstack([100 * lo.values, 100 * hi.values]),
            hovertemplate="<b>%{y} · %{x}</b><br>%{z:.1f}% (95% CI %{customdata[0]:.1f}–%{customdata[1]:.1f}%)"
                          "<extra></extra>"))
        fig.update_layout(height=110 + 70 * len(rate), margin={"l": 10, "r": 10, "t": 20, "b": 40},
                          xaxis_title=cols.replace("_", " "),
                          yaxis={"title": rows.replace("_", " "), "autorange": "reversed", "automargin": True})
        st.plotly_chart(fig, width="stretch")
        st.caption("Each cell: 30-day readmission rate and number of encounters; hover for the 95% Wilson CI. "
                   "Empty cell = no encounters. Cells with small n are unstable.")
        return

    label = dims[-1]                      # drill-down: the detailed level; otherwise the only dimension
    df[label] = df[label].astype(str)
    df = df.sort_values("rate", ascending=False)
    st.plotly_chart(rate_chart(df, label, df[label].iloc[0], overall, "all encounters"), width="stretch")
    st.caption("Bars: 30-day readmission rate with 95% Wilson CI, highest in blue; dashed line: rate in all "
               f"99,340 encounters ({pct(overall)}). Sorted by rate.")


# ===========================================================================
# Tab 4 — data quality
# ===========================================================================
def raw_quality() -> None:
    """Assessment of the raw data before any processing (report Figures 1 and 2)."""
    st.subheader("Raw data before processing")
    st.caption("101,766 encounters of 71,518 patients, as downloaded from UCI (before integration and cleaning).")
    missing = pd.read_csv(VIZ_TABLES / "fig01_missing_raw_data.csv")
    per_patient = pd.read_csv(VIZ_TABLES / "fig02_encounters_per_patient_data.csv")

    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Missing values, 'unknown' codes and tests not done (% of 101,766 encounters)**")
        kinds = list(RAW_KINDS)
        sizes = [int((missing["kind"] == k).sum()) for k in kinds]
        fig = make_subplots(rows=len(kinds), cols=1, shared_xaxes=True, vertical_spacing=0.09,
                            row_heights=sizes, subplot_titles=[RAW_KINDS[k][0] for k in kinds])
        for row, kind in enumerate(kinds, start=1):
            part = missing[missing["kind"] == kind].sort_values("pct", ascending=False)
            labels = [RAW_LABELS.get(c, c) for c in part["column"]]
            text = [("<0.01%" if v < 0.01 else f"{v:.2f}%" if v < 1 else f"{v:.1f}%") + f"  ({n:,})"
                    for v, n in zip(part["pct"], part["n"])]
            fig.add_trace(go.Bar(
                x=part["pct"], y=labels, orientation="h", marker_color=RAW_KINDS[kind][1],
                text=text, textposition="outside", cliponaxis=False, textfont={"color": INK, "size": 12},
                hovertemplate="<b>%{y}</b><br>%{x:.2f}% of encounters<extra></extra>"), row=row, col=1)
            fig.update_yaxes(autorange="reversed", automargin=True, row=row, col=1)
        fig.update_xaxes(range=[0, 125], ticksuffix="%", gridcolor=LIGHT, tickvals=[0, 20, 40, 60, 80, 100])
        fig.update_xaxes(title_text="Share of all encounters (raw data)", row=len(kinds), col=1)
        fig.update_annotations(font={"size": 13, "color": INK}, xanchor="left", x=0)
        fig.update_layout(height=34 * len(missing) + 220, plot_bgcolor="white", showlegend=False,
                          margin={"l": 10, "r": 30, "t": 30, "b": 50})
        st.plotly_chart(fig, width="stretch")
        st.caption("Three kinds of 'missing', handled differently: weight (96.9% missing) is dropped; "
                   "payer_code and medical_specialty get a 'Missing' level; 'unknown' admission codes are "
                   "grouped as 'Other / unknown'; 'None' for HbA1c and glucose means the test was not done "
                   "and is kept as 'Not measured'. The exposure, outcome and age have no missing values.")
    with right:
        st.markdown("**Encounters per patient (71,518 patients)**")
        repeated = per_patient.loc[per_patient["encounters_per_patient"] != "1", "patients"].sum()
        colors = [GREY if str(k) == "1" else BLUE for k in per_patient["encounters_per_patient"]]
        fig = go.Figure(go.Bar(
            x=per_patient["encounters_per_patient"].astype(str), y=per_patient["patients"], marker_color=colors,
            text=[f"{n:,}<br>({v:.1f}%)" for n, v in zip(per_patient["patients"], per_patient["pct"])],
            textposition="outside", cliponaxis=False, textfont={"color": INK, "size": 12},
            hovertemplate="%{x} encounter(s): %{y:,} patients<extra></extra>"))
        fig.update_layout(height=34 * len(missing) + 220, plot_bgcolor="white", showlegend=False,
                          margin={"l": 10, "r": 10, "t": 30, "b": 50},
                          xaxis={"title": "Encounters per patient in the data", "type": "category"},
                          yaxis={"title": "Patients", "gridcolor": LIGHT, "automargin": True, "tickformat": ",",
                                 "range": [0, per_patient["patients"].max() * 1.18]})
        st.plotly_chart(fig, width="stretch")
        st.caption(f"{repeated:,} patients have 2 or more encounters; these encounters are 46.2% of all "
                   "encounters. They are not independent, so the 95% CIs of the ORs use cluster-robust "
                   "standard errors by patient.")


def data_quality() -> None:
    purpose("Hospital quality manager; analysts reading the results.",
            "How good is the raw data before processing, how many encounters were removed and why, "
            "and how complete and valid are the fields used?",
            "Whether the data are fit to answer the question, and which fields to read with care.")

    log = pd.read_csv(QUALITY_DIR / "cleaning_log.csv")
    raw_n, final_n = int(log["rows_before"].iloc[0]), int(log["rows_after"].iloc[-1])
    q1, q2, q3 = st.columns(3)
    q1.metric("Raw encounters", f"{raw_n:,}")
    q2.metric("Removed", f"{raw_n - final_n:,}", f"-{(raw_n - final_n) / raw_n:.1%}", delta_color="off")
    q3.metric("Analysis sample", f"{final_n:,}")

    raw_quality()

    st.subheader("Sample selection (cleaning rules)")
    st.dataframe(log.rename(columns={"rule": "Rule", "rows_before": "Encounters before",
                                     "rows_after": "Encounters after", "rows_removed": "Removed",
                                     "detail": "Detail"}),
                 hide_index=True, width="stretch")

    st.subheader("Missing values before and after cleaning")
    comp = pd.read_csv(QUALITY_DIR / "completeness.csv")
    comp = comp[~comp["column"].str.endswith("_group")].sort_values("pct_missing_before")
    fig = go.Figure()
    fig.add_trace(go.Bar(y=comp["column"], x=comp["pct_missing_before"], orientation="h", name="Raw",
                         marker_color=GREY, text=[f"{v:.2f}%" for v in comp["pct_missing_before"]],
                         textposition="outside", cliponaxis=False))
    fig.add_trace(go.Bar(y=comp["column"], x=comp["pct_missing_after"].fillna(0), orientation="h",
                         name="Cleaned", marker_color=BLUE,
                         text=["column dropped" if pd.isna(v) else f"{v:.2f}%" for v in comp["pct_missing_after"]],
                         textposition="outside", cliponaxis=False))
    fig.update_layout(barmode="group", height=60 * len(comp) + 100, plot_bgcolor="white",
                      margin={"l": 10, "r": 60, "t": 30, "b": 40},
                      xaxis={"title": "Missing ('?') — % of encounters", "ticksuffix": "%", "gridcolor": LIGHT,
                             "range": [0, 115]},
                      legend={"orientation": "h", "y": 1.08, "x": 0})
    st.plotly_chart(fig, width="stretch")
    st.caption("weight is dropped (97% missing). payer_code, medical_specialty and race keep a 'Missing' "
               "category. HbA1c and glucose 'None' means the test was not done; it is not missing data.")

    st.subheader("Quality checks (completeness, validity, consistency, uniqueness)")
    qm = pd.read_csv(QUALITY_DIR / "quality_metrics.csv")
    st.dataframe(qm.rename(columns={"dimension": "Dimension", "check": "Check", "before_pct": "Raw (% passing)",
                                    "after_pct": "Cleaned (% passing)"})[
                     ["Dimension", "Check", "Raw (% passing)", "Cleaned (% passing)"]],
                 hide_index=True, width="stretch")
    st.caption("Source: docs/quality/ (pipeline/03_clean.py, pipeline/04_quality.py). The dataset has no "
               "hospital identifier or location, so no comparison between hospitals or map is possible.")


tab_main, tab_explore, tab_olap, tab_quality = st.tabs(
    ["Main result", "Explore by group", "OLAP queries", "Data quality"])
with tab_main:
    main_result()
with tab_explore:
    explore()
with tab_olap:
    olap_tab()
with tab_quality:
    data_quality()
