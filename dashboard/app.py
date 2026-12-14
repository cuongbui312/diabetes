"""
Interactive readmission dashboard (Pair C) — visual 5.

Three tabs share the same sidebar filters:

Tab 1 "Prior admissions"  (the research question of the project)
    User     : discharge team / diabetes care lead
    Question : how does 30-day readmission change with the number of inpatient
               admissions in the past year, and in which patient groups?
    Decision : which patients get transition-nurse follow-up at discharge

Tab 2 "Readmission hotspots"
    User     : hospital quality manager
    Question : where are 30-day readmissions concentrated?
    Decision : where to assign care-transition nurses

Tab 3 "HbA1c testing"  (descriptive)
    User     : diabetes care lead
    Question : where is HbA1c testing still rare, and how do readmission rates
               differ by testing?
    Decision : where to start a routine-testing protocol

Reads the DuckDB star schema built by pipeline/05_load_star.py, and the crude and
adjusted odds ratios from results/main_table.csv (analysis/03_regression.py).
If the warehouse does not exist yet (e.g. on Streamlit Community Cloud, where data/
is not in git), the app builds it once on start-up: download from UCI, then
pipeline steps 02, 03 and 05.

Run      : streamlit run dashboard/app.py
"""
import subprocess
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PIPELINE_DIR = Path(__file__).resolve().parents[1] / "pipeline"
sys.path.insert(0, str(PIPELINE_DIR))
from common import RESULTS_DIR, WAREHOUSE_PATH, wilson_ci  # noqa: E402

# Pipeline steps needed to build the warehouse from nothing
BUILD_STEPS = ["00_download.py", "02_integrate.py", "03_clean.py", "05_load_star.py"]

BLUE, GREY, INK = "#0072B2", "#9A9A9A", "#222222"     # Okabe-Ito blue + neutral grey

# The star schema joined into one wide row per encounter.
BASE_QUERY = """
    FROM fact_encounter f
    JOIN dim_patient   p USING (patient_key)
    JOIN dim_admission a USING (admission_key)
    JOIN dim_discharge d USING (discharge_key)
    JOIN dim_specialty s USING (specialty_key)
    JOIN dim_diagnosis g USING (diagnosis_key)
"""

# SQL expressions used in several queries
TESTED = "CASE WHEN f.a1c_result <> 'Not measured' THEN 1 ELSE 0 END"
# HbA1c in the 4 groups of Strack et al. (2014), same as pipeline/groupings.py
HBA1C_GROUP = """
    CASE WHEN f.a1c_result = 'Not measured'       THEN '1 Not measured'
         WHEN f.a1c_result IN ('Norm', '>7')      THEN '2 Below 8%'
         WHEN f.a1c_result = '>8' AND NOT f.med_change THEN '3 Above 8%, no med change'
         ELSE '4 Above 8%, med changed' END"""

# Prior-year inpatient admissions in 4 groups (the exposure of the analysis)
PRIOR_GROUP = """
    CASE WHEN f.number_inpatient = 0 THEN '1 0'
         WHEN f.number_inpatient = 1 THEN '2 1'
         WHEN f.number_inpatient = 2 THEN '3 2'
         ELSE '4 ≥3' END"""

# Sidebar filters: label -> column in the joined query
FILTERS = {
    "Age group": "p.age_group",
    "Admission source": "a.admission_source_group",
    "Discharge destination": "d.discharge_group",
    "Specialty": "s.specialty_group",
    "Primary diagnosis": "g.diag_group",
}
# Breakdowns for the charts (filters + detailed levels for drill-down)
BREAKDOWNS = {**FILTERS,
              "Discharge destination (detailed)": "d.discharge_disposition",
              "Admission source (detailed)": "a.admission_source",
              "Race": "p.race", "Gender": "p.gender"}


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="First start: downloading the data from UCI and building the "
                                "warehouse (about 30 seconds) ...")
def build_warehouse_if_missing() -> None:
    """Run the pipeline steps once if data/warehouse.duckdb does not exist."""
    if WAREHOUSE_PATH.exists():
        return
    for step in BUILD_STEPS:
        subprocess.run([sys.executable, str(PIPELINE_DIR / step)], check=True, cwd=PIPELINE_DIR.parent)


@st.cache_resource
def connect() -> duckdb.DuckDBPyConnection:
    build_warehouse_if_missing()
    return duckdb.connect(str(WAREHOUSE_PATH), read_only=True)


def query(sql: str, params: list | None = None) -> pd.DataFrame:
    # A cursor per query keeps Streamlit's threads from sharing one result
    return connect().cursor().sql(sql, params=params or []).df()


@st.cache_data
def filter_options(column: str) -> list[str]:
    return query(f"SELECT DISTINCT {column} AS v {BASE_QUERY} ORDER BY 1")["v"].tolist()


def where_clause(selected: dict[str, list[str]]) -> tuple[str, list]:
    """Build 'WHERE list_contains(?, col) AND ...' for every filter that is not empty."""
    conditions, params = [], []
    for label, values in selected.items():
        if values:
            conditions.append(f"list_contains(?, {FILTERS[label]})")
            params.append(values)
    return ("WHERE " + " AND ".join(conditions)) if conditions else "", params


def add_rate_and_ci(table: pd.DataFrame, events: str = "readmitted", total: str = "n",
                    prefix: str = "") -> pd.DataFrame:
    """Add <prefix>rate, <prefix>ci_low, <prefix>ci_high (95% Wilson CI) columns."""
    table[f"{prefix}rate"] = table[events] / table[total]
    table[f"{prefix}ci_low"], table[f"{prefix}ci_high"] = wilson_ci(table[events], table[total])
    return table


# ---------------------------------------------------------------------------
# Chart helpers
# ---------------------------------------------------------------------------
def dot_with_ci(table: pd.DataFrame, rate: str, low: str, high: str, label: str, color,
                n: str, events: str, offset: float = 0.0, show_label: bool = True) -> go.Scatter:
    """One series of dots (rate, in %) with horizontal 95% CI lines and a hover tooltip."""
    return go.Scatter(
        x=100 * table[rate], y=table["grp"], mode="markers", name=label,
        marker={"size": 10, "color": color, "line": {"width": 2, "color": "white"}},
        error_x={"type": "data", "symmetric": False, "thickness": 1.5, "width": 0,
                 "array": 100 * (table[high] - table[rate]),
                 "arrayminus": 100 * (table[rate] - table[low]),
                 "color": color if isinstance(color, str) else GREY},
        customdata=np.stack([table[n], table[events], 100 * table[low], 100 * table[high]], axis=1),
        hovertemplate=f"<b>%{{y}}</b> — {label}<br>%{{x:.1f}}% (95% CI %{{customdata[2]:.1f}}–"
                      "%{customdata[3]:.1f}%)<br>%{customdata[1]:,.0f} of %{customdata[0]:,.0f}"
                      "<extra></extra>",
        showlegend=show_label,
    )


def style(fig: go.Figure, n_rows: int, x_title: str) -> go.Figure:
    fig.update_layout(height=max(320, 38 * n_rows + 90), margin={"l": 10, "r": 10, "t": 40, "b": 40},
                      xaxis_title=x_title, plot_bgcolor="white",
                      xaxis={"gridcolor": "#EEEEEE", "rangemode": "tozero"},
                      yaxis={"gridcolor": "white"},
                      legend={"orientation": "h", "y": 1.08, "x": 0})
    return fig


# ---------------------------------------------------------------------------
# Page + shared filters
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Diabetes readmission dashboard", layout="wide")
st.title("Diabetes inpatients: 30-day readmission")
st.caption("Data: Diabetes 130-US hospitals 1999–2008, cleaned encounters (expired / hospice "
           "excluded). Filters on the left apply to all tabs.")

with st.sidebar:
    st.header("Filters")
    st.caption("Empty = all values")
    selected = {label: st.multiselect(label, filter_options(column))
                for label, column in FILTERS.items()}
    st.divider()
    min_n = st.slider("Hide groups smaller than (encounters)", 0, 1000, 100, step=50)

where, params = where_clause(selected)

overall = query("SELECT COUNT(*) AS n, SUM(readmit_30) AS r FROM fact_encounter").iloc[0]
overall_rate = overall["r"] / overall["n"]
kpi = query(f"""
    SELECT COUNT(*) AS n, SUM(readmit_30) AS readmitted, AVG({TESTED}) AS tested,
           AVG(time_in_hospital) AS los
    {BASE_QUERY} {where}""", params).iloc[0]

if kpi["n"] == 0:
    st.warning("No encounters match these filters.")
    st.stop()

tab_prior, tab_hotspots, tab_hba1c = st.tabs(["Prior admissions", "Readmission hotspots", "HbA1c testing"])

# ===========================================================================
# Tab 1 — prior-year admissions (the research question)
# ===========================================================================
with tab_prior:
    st.caption("**User:** discharge team / diabetes care lead · **Question:** how does 30-day "
               "readmission change with the number of inpatient admissions in the past year, and "
               "in which patient groups? · **Decision:** which patients get transition-nurse "
               "follow-up at discharge.")

    prior = query(f"""
        SELECT {PRIOR_GROUP} AS grp, COUNT(*) AS n, SUM(readmit_30) AS readmitted
        {BASE_QUERY} {where}
        GROUP BY 1 ORDER BY 1""", params)
    prior = add_rate_and_ci(prior)
    prior["grp"] = prior["grp"].str[2:]                       # drop the "1 " sort prefix
    by_label = prior.set_index("grp")

    # --- KPIs -------------------------------------------------------------------------------
    def rate_of(labels: list[str]) -> tuple[float, int]:
        rows = by_label.reindex(labels).dropna()
        return (rows["readmitted"].sum() / rows["n"].sum() if len(rows) else np.nan), int(rows["n"].sum())

    r_none, n_none = rate_of(["0"])
    r_two_plus, n_two_plus = rate_of(["2", "≥3"])
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Encounters with ≥1 prior admission", f"{1 - n_none / kpi['n']:.1%}",
              help=f"{int(kpi['n']) - n_none:,} of {int(kpi['n']):,} encounters")
    c2.metric("Readmitted — no prior admission", f"{r_none:.1%}")
    c3.metric("Readmitted — 2 or more", f"{r_two_plus:.1%}", help=f"{n_two_plus:,} encounters")
    c4.metric("Rate ratio, 2+ vs none", f"{r_two_plus / r_none:.1f}×" if r_none else "–",
              help="Crude: not adjusted for case mix. Adjusted odds ratios: table on the right.")

    # --- Chart: rate by number of prior admissions -----------------------------------------
    left, right = st.columns([1, 1])
    with left:
        st.subheader("30-day readmission by prior-year inpatient admissions")
        st.caption("Dot = rate, line = 95% CI. Crude rates, all encounters, filters applied.")
        colors = [GREY if g == "0" else BLUE for g in prior["grp"]]
        fig = go.Figure(dot_with_ci(prior, "rate", "ci_low", "ci_high", "Readmitted < 30 days",
                                    colors, "n", "readmitted", show_label=False))
        fig = style(fig, len(prior), "Readmitted within 30 days (%)")
        # "0", "1", "2" look like numbers: force a category axis, 0 at the top
        fig.update_yaxes(type="category", categoryorder="array",
                         categoryarray=prior["grp"].tolist()[::-1], title="Prior admissions")
        st.plotly_chart(fig, width="stretch")

    # --- Table: crude and adjusted odds ratios from the analysis (Pair B) -------------------
    with right:
        st.subheader("Adjusted odds ratios (analysis 03)")
        st.caption("Logistic regression, first encounter per patient, adjusted for demographics, "
                   "admission, index stay, discharge destination and other prior visits. "
                   "**Not affected by the filters.**")
        or_file = RESULTS_DIR / "main_table.csv"
        if or_file.exists():
            ors = pd.read_csv(or_file)

            def ci_text(row, name):
                if row["prior_admissions"] == "0":
                    return "1.00 (reference)"
                return f"{row[name + '_OR']:.2f} ({row[name + '_ci_low']:.2f}–{row[name + '_ci_high']:.2f})"

            st.dataframe(pd.DataFrame({
                "Prior admissions": ors["prior_admissions"],
                "Readmitted / patients": [f"{e:,} / {n:,}" for e, n in zip(ors["events"], ors["n"])],
                "Crude OR (95% CI)": ors.apply(ci_text, axis=1, name="crude"),
                "Adjusted OR (95% CI)": ors.apply(ci_text, axis=1, name="adjusted"),
            }), hide_index=True, width="stretch")
            p_trend = ors["p_trend_adjusted"].iloc[0]
            dose = pd.read_csv(RESULTS_DIR / "dose_response.csv").set_index("model")
            per_admission = dose.loc["adjusted, per admission"]
            st.caption(f"Adjusted p for trend {'< 0.001' if p_trend < 0.001 else f'= {p_trend:.3f}'}. "
                       f"The rise is close to log-linear: each extra prior admission multiplies the "
                       f"odds by {per_admission['OR']:.2f} ({per_admission['ci_low']:.2f}–"
                       f"{per_admission['ci_high']:.2f}).")
        else:
            st.info("Run `python analysis/03_regression.py` to add the adjusted odds ratios.")

    # --- Chart: none vs any prior admission, by patient group --------------------------------
    prior_breakdown = st.selectbox("Compare no vs any prior admission by", list(BREAKDOWNS),
                                   index=list(BREAKDOWNS).index("Age group"), key="prior_breakdown")
    column = BREAKDOWNS[prior_breakdown]
    by_group = query(f"""
        SELECT {column} AS grp,
               COUNT(*)                                                    AS n,
               SUM(CASE WHEN f.number_inpatient > 0 THEN 1 ELSE 0 END)     AS n_any,
               SUM(CASE WHEN f.number_inpatient > 0 THEN readmit_30 END)   AS readmitted_any,
               SUM(CASE WHEN f.number_inpatient = 0 THEN readmit_30 END)   AS readmitted_none
        {BASE_QUERY} {where}
        GROUP BY 1""", params)
    by_group = by_group[by_group["n"] >= min_n].fillna(0).copy()
    by_group["n_none"] = by_group["n"] - by_group["n_any"]
    by_group = by_group[(by_group["n_any"] > 0) & (by_group["n_none"] > 0)]
    by_group = add_rate_and_ci(by_group, "readmitted_any", "n_any", prefix="a_")
    by_group = add_rate_and_ci(by_group, "readmitted_none", "n_none", prefix="z_")
    by_group = by_group.sort_values("a_rate")                                 # sorted by value
    st.subheader(f"No vs any prior admission, by {prior_breakdown.lower()}")
    st.caption("Grey = no prior admission, blue = 1 or more. A wide gap = the group where prior "
               "admissions separate high from low risk best.")
    fig = go.Figure([
        dot_with_ci(by_group, "z_rate", "z_ci_low", "z_ci_high", "No prior admission", GREY,
                    "n_none", "readmitted_none"),
        dot_with_ci(by_group, "a_rate", "a_ci_low", "a_ci_high", "1+ prior admissions", BLUE,
                    "n_any", "readmitted_any"),
    ])
    st.plotly_chart(style(fig, len(by_group), "Readmitted within 30 days (%)"), width="stretch")

# ===========================================================================
# Tab 2 — where are readmissions concentrated? (quality manager)
# ===========================================================================
with tab_hotspots:
    st.caption("**User:** hospital quality manager · **Question:** which patient groups have the "
               "most and the highest-rate 30-day readmissions? · **Decision:** where to assign "
               "care-transition nurses.")

    rate = kpi["readmitted"] / kpi["n"]
    low, high = wilson_ci(kpi["readmitted"], kpi["n"])
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Encounters", f"{int(kpi['n']):,}")
    c2.metric("Readmitted < 30 days", f"{rate:.1%}",
              # compare with all encounters only when a filter is set (otherwise it is always 0)
              delta=f"{100 * (rate - overall_rate):+.1f} pts vs all" if where else None,
              delta_color="inverse",
              help=f"95% CI {low:.1%}–{high:.1%}")
    c3.metric("HbA1c tested", f"{kpi['tested']:.1%}")
    c4.metric("Mean length of stay", f"{kpi['los']:.1f} days")

    breakdown_label = st.selectbox("Break down readmission rate by", list(BREAKDOWNS), index=2,
                                   key="hotspot_breakdown")
    column = BREAKDOWNS[breakdown_label]
    groups = query(f"""
        SELECT {column} AS grp, COUNT(*) AS n, SUM(readmit_30) AS readmitted
        {BASE_QUERY} {where}
        GROUP BY 1""", params)
    groups = add_rate_and_ci(groups[groups["n"] >= min_n].copy())
    # Excess readmissions = how many more than expected at the hospital-wide rate.
    # A large excess = many avoidable readmissions -> where a nurse has most impact.
    groups["excess"] = groups["readmitted"] - groups["n"] * overall_rate
    groups["above_average"] = groups["ci_low"] > overall_rate          # whole CI above the average
    groups = groups.sort_values("rate")                                 # sorted by value

    left, right = st.columns([3, 2])
    with left:
        st.subheader(f"30-day readmission rate by {breakdown_label.lower()}")
        st.caption("Dot = rate, line = 95% CI. Blue = the whole CI is above the hospital-wide rate.")
        colors = np.where(groups["above_average"], BLUE, GREY).tolist()
        fig = go.Figure(dot_with_ci(groups, "rate", "ci_low", "ci_high", "Readmitted < 30 days",
                                    colors, "n", "readmitted", show_label=False))
        fig.add_vline(x=100 * overall_rate, line_dash="dash", line_color=INK,
                      annotation_text=f"all encounters {overall_rate:.1%}", annotation_position="top")
        st.plotly_chart(style(fig, len(groups), "Readmitted within 30 days (%)"), width="stretch")

    with right:
        st.subheader("Where would a nurse prevent most readmissions?")
        st.caption("Excess = readmissions above what the hospital-wide rate would give. "
                   "Large excess = high rate × many patients.")
        table = groups.sort_values("excess", ascending=False)[["grp", "n", "readmitted", "rate", "excess"]]
        st.dataframe(
            table.rename(columns={"grp": breakdown_label, "n": "Encounters", "readmitted": "Readmitted",
                                  "rate": "Rate", "excess": "Excess readmissions"}),
            hide_index=True, width="stretch",
            column_config={"Rate": st.column_config.NumberColumn(format="percent"),
                           "Excess readmissions": st.column_config.NumberColumn(format="%.0f")})

# ===========================================================================
# Tab 3 — HbA1c testing (diabetes care lead), descriptive
# ===========================================================================
with tab_hba1c:
    st.caption("**User:** diabetes care lead · **Question:** where is HbA1c testing still rare, and "
               "how do readmission rates differ by testing? · **Decision:** where to start a "
               "routine-testing protocol. Crude rates only (descriptive).")

    # --- KPIs: tested vs not tested in the filtered population ---------------------------
    split = query(f"""
        SELECT {TESTED} AS tested, COUNT(*) AS n, SUM(readmit_30) AS readmitted
        {BASE_QUERY} {where}
        GROUP BY 1""", params).set_index("tested")
    split = add_rate_and_ci(split)
    r_tested = split["rate"].get(1, np.nan)
    r_untested = split["rate"].get(0, np.nan)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("HbA1c tested", f"{kpi['tested']:.1%}",
              help=f"{int(split['n'].get(1, 0)):,} of {int(kpi['n']):,} encounters")
    c2.metric("Readmitted — tested", f"{r_tested:.1%}",
              help=f"95% CI {split['ci_low'].get(1, np.nan):.1%}–{split['ci_high'].get(1, np.nan):.1%}")
    c3.metric("Readmitted — not tested", f"{r_untested:.1%}",
              help=f"95% CI {split['ci_low'].get(0, np.nan):.1%}–{split['ci_high'].get(0, np.nan):.1%}")
    if {0, 1} <= set(split.index):
        # Risk difference with a simple Wald 95% CI
        diff = r_tested - r_untested
        se = np.sqrt(sum(split.loc[g, "rate"] * (1 - split.loc[g, "rate"]) / split.loc[g, "n"] for g in (0, 1)))
        c4.metric("Difference (tested − not)", f"{100 * diff:+.1f} pts",
                  help=f"95% CI {100 * (diff - 1.96 * se):+.1f} to {100 * (diff + 1.96 * se):+.1f} pts. "
                       "Crude: not adjusted for case mix.")

    # --- Chart 1: readmission tested vs not tested, by group ------------------------------
    hba1c_breakdown = st.selectbox("Compare tested vs not tested by", list(BREAKDOWNS),
                                   index=list(BREAKDOWNS).index("Primary diagnosis"),
                                   key="hba1c_breakdown")
    column = BREAKDOWNS[hba1c_breakdown]
    by_group = query(f"""
        SELECT {column} AS grp,
               COUNT(*)                                         AS n,
               SUM({TESTED})                                    AS n_tested,
               SUM(CASE WHEN {TESTED} = 1 THEN readmit_30 END)  AS readmitted_tested,
               SUM(CASE WHEN {TESTED} = 0 THEN readmit_30 END)  AS readmitted_untested
        {BASE_QUERY} {where}
        GROUP BY 1""", params)
    by_group = by_group[by_group["n"] >= min_n].fillna(0).copy()
    by_group["n_untested"] = by_group["n"] - by_group["n_tested"]
    by_group = by_group[(by_group["n_tested"] > 0) & (by_group["n_untested"] > 0)]
    by_group = add_rate_and_ci(by_group, "readmitted_tested", "n_tested", prefix="t_")
    by_group = add_rate_and_ci(by_group, "readmitted_untested", "n_untested", prefix="u_")
    by_group = add_rate_and_ci(by_group, "n_tested", "n", prefix="test_")     # testing rate
    by_group = by_group.sort_values("u_rate")                                 # sorted by value

    left, right = st.columns(2)
    with left:
        st.subheader(f"Readmission: tested vs not tested, by {hba1c_breakdown.lower()}")
        st.caption("Dots = 30-day readmission rate, lines = 95% CI. Blue below grey = lower "
                   "readmission when tested. Crude rates, all encounters.")
        fig = go.Figure([
            dot_with_ci(by_group, "u_rate", "u_ci_low", "u_ci_high", "Not tested", GREY,
                        "n_untested", "readmitted_untested"),
            dot_with_ci(by_group, "t_rate", "t_ci_low", "t_ci_high", "HbA1c tested", BLUE,
                        "n_tested", "readmitted_tested"),
        ])
        st.plotly_chart(style(fig, len(by_group), "Readmitted within 30 days (%)"), width="stretch")

    with right:
        st.subheader(f"Where is HbA1c testing rare? By {hba1c_breakdown.lower()}")
        st.caption("Share of encounters with an HbA1c test, 95% CI. Groups with low testing and a "
                   "clear benefit are where a routine-testing protocol would change most.")
        testing = by_group.sort_values("test_rate")
        fig = go.Figure(dot_with_ci(testing, "test_rate", "test_ci_low", "test_ci_high",
                                    "HbA1c tested", BLUE, "n", "n_tested", show_label=False))
        fig.add_vline(x=100 * kpi["tested"], line_dash="dash", line_color=INK,
                      annotation_text=f"filtered average {kpi['tested']:.1%}", annotation_position="top")
        st.plotly_chart(style(fig, len(testing), "Encounters with HbA1c tested (%)"), width="stretch")

    # --- Chart 2: readmission by HbA1c result (Strack's 4 groups) --------------------------
    with st.container():
        st.subheader("Readmission by HbA1c result")
        st.caption("The 4 groups of Strack et al. (2014). Above 8% = poorly controlled diabetes; "
                   "'med changed' = diabetes medication changed during the stay.")
        result = query(f"""
            SELECT {HBA1C_GROUP} AS grp, COUNT(*) AS n, SUM(readmit_30) AS readmitted
            {BASE_QUERY} {where}
            GROUP BY 1 ORDER BY 1 DESC""", params)
        result = add_rate_and_ci(result)
        result["grp"] = result["grp"].str[2:]                  # drop the "1 " sort prefix
        colors = [GREY if g == "Not measured" else BLUE for g in result["grp"]]
        fig = go.Figure(dot_with_ci(result, "rate", "ci_low", "ci_high", "Readmitted < 30 days",
                                    colors, "n", "readmitted", show_label=False))
        st.plotly_chart(style(fig, len(result), "Readmitted within 30 days (%)"), width="stretch")


st.divider()
st.caption("Notes: dashboard rates are crude (not adjusted for case mix) and use all encounters; "
           "adjusted odds ratios (first encounter per patient) are in the Prior admissions tab and "
           "the report. All results are associations from observational data, not proof of cause. "
           "No map is shown because the dataset has no hospital location. Groups smaller than the "
           "slider value are hidden because their rates are unstable.")
