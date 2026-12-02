"""
Interactive readmission dashboard (Pair C) — visual 5.

Two tabs share the same sidebar filters:

Tab 1 "Readmission hotspots"
    User     : hospital quality manager
    Question : where are 30-day readmissions concentrated?
    Decision : where to assign care-transition nurses

Tab 2 "HbA1c testing"
    User     : diabetes care lead
    Question : is HbA1c testing linked to lower readmission, for which patients,
               and where is testing still rare?
    Decision : whether, and where first, to make HbA1c testing a routine protocol

Reads the DuckDB star schema built by pipeline/05_load_star.py, and the adjusted
odds ratios from results/regression_hba1c_by_diag.csv (analysis/03_regression.py).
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
           "excluded). Filters on the left apply to both tabs.")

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

tab_hotspots, tab_hba1c = st.tabs(["Readmission hotspots", "HbA1c testing"])

# ===========================================================================
# Tab 1 — where are readmissions concentrated? (quality manager)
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
# Tab 2 — HbA1c testing (diabetes care lead)
# ===========================================================================
with tab_hba1c:
    st.caption("**User:** diabetes care lead · **Question:** is HbA1c testing during the stay "
               "linked to lower 30-day readmission, for which patients, and where is testing still "
               "rare? · **Decision:** whether, and where first, to make HbA1c testing routine.")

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
    left, right = st.columns(2)
    with left:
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

    # --- Table: adjusted odds ratios from the regression (Pair B) ---------------------------
    with right:
        st.subheader("Adjusted effect of testing, by primary diagnosis")
        st.caption("Odds ratio of 30-day readmission, tested vs not tested, from the logistic model "
                   "with HbA1c × diagnosis interaction, adjusted for age, sex, race, admission, "
                   "discharge, specialty, utilisation. First encounter per patient. "
                   "**Not affected by the filters.** OR < 1 with CI below 1 = lower readmission.")
        or_file = RESULTS_DIR / "regression_hba1c_by_diag.csv"
        if or_file.exists():
            ors = pd.read_csv(or_file).sort_values("OR")
            ors["Clear link?"] = np.where(ors["ci_high"] < 1, "Yes, lower",
                                          np.where(ors["ci_low"] > 1, "Yes, higher", "No"))
            st.dataframe(
                ors[["diag_group", "n", "n_tested", "OR", "ci_low", "ci_high", "p", "Clear link?"]]
                .rename(columns={"diag_group": "Primary diagnosis", "n": "Patients",
                                 "n_tested": "Tested", "ci_low": "95% CI low",
                                 "ci_high": "95% CI high"}),
                hide_index=True, width="stretch",
                column_config={c: st.column_config.NumberColumn(format="%.2f")
                               for c in ["OR", "95% CI low", "95% CI high"]}
                | {"p": st.column_config.NumberColumn(format="%.3f")})
        else:
            st.info("Run `python analysis/03_regression.py` to add the adjusted odds ratios.")

st.divider()
st.caption("Notes: dashboard rates are crude (not adjusted for case mix); adjusted odds ratios are in "
           "the report. HbA1c results are associations from observational data, not proof that "
           "testing causes fewer readmissions. No map is shown because the dataset has no hospital "
           "location. Groups smaller than the slider value are hidden because their rates are unstable.")
