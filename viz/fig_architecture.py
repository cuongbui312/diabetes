"""
System overview architecture diagram (Section 3 of the report and slides).

  Figure S1  fig00_system_overview  End-to-end system architecture:
             UCI / Lookups -> FastAPI + MinIO -> ETL & Pandera -> PostgreSQL + DuckDB
             -> Statistical analysis, figures & Streamlit dashboard (Docker Compose).

Reads : nothing (architecture specification matching docker-compose.yml, api/main.py,
        pipeline/etl_runner.py, analysis/main_table.py, dashboard/app.py)
Writes: viz/figures/fig00_system_overview.png (300 dpi) + .svg
Run   : python viz/fig_architecture.py
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vizkit import BLUE, GREY, INK, MUTED, ORANGE, Entry, footer, register, save_figure  # noqa: E402

DARK_BLUE = "#0B3C5D"
BLUE_FILL = "#EAF3FA"
INK_FILL = "#EEF3F7"
ORANGE_FILL = "#FDF6E7"
SOFT_BG = "#F8FAFB"
BORDER_LIGHT = "#C8D5DF"


def _draw_box(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str,
    lines: list[str],
    edge: str = BLUE,
    face: str = "white",
    header_bg: str | None = None,
    title_color: str = INK,
    lw: float = 1.3,
) -> tuple[float, float, float, float]:
    """Draw a rounded card with an optional coloured header strip."""
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            facecolor=face,
            edgecolor=edge,
            linewidth=lw,
            zorder=2,
        )
    )
    if header_bg:
        bar_h = 0.42
        ax.add_patch(
            FancyBboxPatch(
                (x, y + h - bar_h),
                w,
                bar_h,
                boxstyle="round,pad=0.02,rounding_size=0.10",
                facecolor=header_bg,
                edgecolor=edge,
                linewidth=lw,
                zorder=3,
            )
        )
        ax.add_patch(
            plt.Rectangle(
                (x, y + h - bar_h),
                w,
                0.14,
                facecolor=header_bg,
                edgecolor="none",
                zorder=3,
            )
        )
        ax.text(
            x + 0.14,
            y + h - 0.21,
            title,
            fontsize=8.0,
            weight="bold",
            va="center",
            color="white",
            zorder=4,
        )
        top_y = y + h - bar_h - 0.14
    else:
        ax.text(
            x + 0.14,
            y + h - 0.14,
            title,
            fontsize=8.0,
            weight="bold",
            va="top",
            color=title_color,
            zorder=4,
        )
        top_y = y + h - 0.42

    if subtitle:
        ax.text(
            x + 0.14,
            top_y,
            subtitle,
            fontsize=6.6,
            style="italic",
            va="top",
            color=MUTED,
            zorder=4,
        )
        top_y -= 0.28

    if lines:
        ax.text(
            x + 0.14,
            top_y,
            "\n".join(lines),
            fontsize=6.7,
            va="top",
            color=INK,
            linespacing=1.40,
            zorder=4,
        )
    return (x, y, w, h)


def _arrow(
    ax,
    start: tuple[float, float],
    end: tuple[float, float],
    label: str = "",
    color: str = DARK_BLUE,
    ls: str = "-",
    rad: float = 0.0,
    label_pos: tuple[float, float] | None = None,
    label_offset: tuple[float, float] = (0.0, 0.12),
    ha: str = "center",
    va: str = "bottom",
    lw: float = 1.25,
    bg: str = "white",
) -> None:
    patch = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>,head_length=5.5,head_width=3.2",
        connectionstyle=f"arc3,rad={rad}",
        color=color,
        linewidth=lw,
        linestyle=ls,
        zorder=5,
    )
    ax.add_patch(patch)
    if label:
        if label_pos is not None:
            mx, my = label_pos
        else:
            mx = (start[0] + end[0]) / 2 + label_offset[0]
            my = (start[1] + end[1]) / 2 + label_offset[1]
        ax.text(
            mx,
            my,
            label,
            fontsize=6.2,
            color=color,
            weight="bold" if color == ORANGE else "normal",
            ha=ha,
            va=va,
            zorder=6,
            bbox=dict(facecolor=bg, edgecolor="none", alpha=0.92, pad=0.7),
        )


def fig_system_overview() -> None:
    fig, ax = plt.subplots(figsize=(12.6, 5.9))
    ax.set_xlim(0, 16.0)
    ax.set_ylim(0.15, 7.10)
    ax.axis("off")

    # --- Column stage headers ----------------------------------------------------------
    stages = [
        (0.15, 2.75, "1. DATA SOURCES"),
        (3.75, 3.25, "2. INGESTION & DATA LAKE"),
        (7.95, 4.10, "3. ETL & DATA WAREHOUSE"),
        (12.90, 2.95, "4. ANALYTICS & DELIVERY"),
    ]
    for sx, sw, stitle in stages:
        ax.add_patch(
            FancyBboxPatch(
                (sx, 6.45),
                sw,
                0.38,
                boxstyle="round,pad=0.02,rounding_size=0.08",
                facecolor=INK_FILL,
                edgecolor=BORDER_LIGHT,
                linewidth=0.8,
                zorder=1,
            )
        )
        ax.text(
            sx + sw / 2,
            6.64,
            stitle,
            fontsize=7.6,
            weight="bold",
            color=DARK_BLUE,
            ha="center",
            va="center",
            zorder=2,
        )

    # --- Docker Compose runtime boundary -----------------------------------------------
    ax.add_patch(
        FancyBboxPatch(
            (3.55, 0.30),
            12.40,
            5.95,
            boxstyle="round,pad=0.02,rounding_size=0.16",
            facecolor=SOFT_BG,
            edgecolor=BLUE,
            linewidth=1.1,
            linestyle="--",
            zorder=0,
        )
    )
    ax.text(
        9.75,
        0.44,
        "Docker Compose Stack (docker-compose.yml)  ·  Services: api (:8000) · minio (:9000/:9001) · postgres (:5432) · dashboard (:8501)",
        fontsize=6.7,
        weight="bold",
        color=BLUE,
        va="bottom",
        ha="center",
        zorder=2,
    )

    # --- Column 1: Data Sources --------------------------------------------------------
    src = _draw_box(
        ax,
        0.15,
        3.82,
        2.75,
        2.22,
        "UCI Repository (#296)",
        "Health Facts EHR (1999–2008)",
        [
            "• diabetic_data.csv",
            "   101,766 rows × 50 cols",
            "• IDS_mapping.csv",
            "• SHA-256 verified",
            "   (00_download.py / UI)",
        ],
        edge=GREY,
        face="white",
        header_bg=DARK_BLUE,
    )
    lkp = _draw_box(
        ax,
        0.15,
        1.15,
        2.75,
        1.95,
        "Reference Lookups",
        "pipeline/lookups/",
        [
            "• icd9_groups.csv",
            "   (Strack 2014 ranges)",
            "• drug_classes.csv",
            "   (23 diabetes drugs)",
            "• common.py / groupings.py",
        ],
        edge=GREY,
        face="white",
    )

    # --- Column 2: Ingestion & Data Lake -----------------------------------------------
    api = _draw_box(
        ax,
        3.75,
        3.90,
        3.25,
        2.14,
        "FastAPI Swagger Service",
        "api/main.py  ·  port :8000/docs",
        [
            "• POST /sources/upload (validate)",
            "• GET  /sources/versions",
            "• POST /etl/trigger & /webhook",
            "• GET  /etl/runs  (audit log)",
            "• GET  /warehouse/summary",
        ],
        edge=BLUE,
        face="white",
        header_bg=BLUE,
    )
    minio = _draw_box(
        ax,
        3.75,
        1.08,
        3.25,
        2.10,
        "MinIO Object Storage",
        "diabetes-datalake (:9000 / :9001)",
        [
            "• S3 versioning + JSON manifests",
            "• raw/      immutable source CSVs",
            "• cleaned/  decoded & clean Parquet",
            "• curated/  encounters.parquet",
            "• Emits ObjectCreated webhooks",
        ],
        edge=DARK_BLUE,
        face=INK_FILL,
        header_bg=DARK_BLUE,
    )

    # --- Column 3: ETL & Data Warehouse ------------------------------------------------
    etl = _draw_box(
        ax,
        7.95,
        3.82,
        4.10,
        2.22,
        "ETL & Quality Pipeline",
        "pipeline/etl_runner.py  ·  steps 01–06",
        [
            "01 Profile   → missing & repeat-patient audit",
            "02 Integrate → IDS, ICD-9 & 23 drug classes",
            "03 Clean     → rules R1–R6 (101,766 → 99,340)",
            "04 Quality   → 4 dimensions + Pandera gate",
            "06 Features  → curated Parquet + dictionary",
        ],
        edge=BLUE,
        face=BLUE_FILL,
        header_bg=BLUE,
        lw=1.5,
    )
    pg = _draw_box(
        ax,
        7.95,
        1.08,
        1.98,
        2.02,
        "PostgreSQL 16",
        "diabetes_dw (:5432)",
        [
            "• Star schema:",
            "   fact_encounter",
            "   6 dims + 2 bridges",
            "• etl_run lineage",
            "• Bulk COPY load",
        ],
        edge=DARK_BLUE,
        face="white",
        header_bg=DARK_BLUE,
    )
    duck = _draw_box(
        ax,
        10.07,
        1.08,
        1.98,
        2.02,
        "DuckDB",
        "warehouse.duckdb",
        [
            "• Synced star schema",
            "   (99,340 fact rows)",
            "• PK / FK enforced",
            "• Read-only mount",
            "   for OLAP & UI",
        ],
        edge=BLUE,
        face="white",
        header_bg=BLUE,
    )

    # --- Column 4: Analytics & Delivery ------------------------------------------------
    stat = _draw_box(
        ax,
        12.90,
        3.90,
        2.95,
        2.14,
        "Statistics & Viz",
        "analysis/main_table.py · viz/",
        [
            "• Logistic regression (statsmodels)",
            "• Crude & age-adjusted ORs",
            "• Cluster-robust SE (patient_nbr)",
            "• results/main_table.csv / .md",
            "• 300-dpi PNG/SVG figures",
        ],
        edge=GREY,
        face="white",
        header_bg=DARK_BLUE,
    )
    dash = _draw_box(
        ax,
        12.90,
        1.08,
        2.95,
        2.18,
        "Streamlit Dashboard",
        "dashboard/app.py (:8501 / Cloud)",
        [
            "• 4 tabs: Main result, Explore",
            "   by group, OLAP, Data quality",
            "• Live SQL on DuckDB (read-only)",
            "• Users: Quality Mgr, Discharge",
            "   Team, Diabetes Care Lead",
        ],
        edge=ORANGE,
        face=ORANGE_FILL,
        header_bg=ORANGE,
        lw=1.5,
    )

    # --- Arrows ------------------------------------------------------------------------
    # 1. UCI -> FastAPI
    _arrow(
        ax,
        (src[0] + src[2], 4.95),
        (api[0], 4.95),
        "Upload\nCSV",
        color=DARK_BLUE,
        label_offset=(0.0, 0.14),
    )

    # 2. FastAPI -> MinIO (down, left lane)
    _arrow(
        ax,
        (api[0] + 1.05, api[1]),
        (minio[0] + 1.05, minio[1] + minio[3]),
        "Versioned\nraw/",
        color=DARK_BLUE,
        label_pos=(api[0] + 0.45, 3.54),
        va="center",
        bg=SOFT_BG,
    )

    # 3. MinIO -> FastAPI (webhook up, right lane)
    _arrow(
        ax,
        (minio[0] + 2.25, minio[1] + minio[3]),
        (api[0] + 2.25, api[1]),
        "Webhook",
        color=ORANGE,
        ls="--",
        label_pos=(api[0] + 2.75, 3.54),
        va="center",
        bg=SOFT_BG,
    )

    # 4. FastAPI -> ETL (trigger event)
    _arrow(
        ax,
        (api[0] + api[2], 5.18),
        (etl[0], 5.18),
        "Trigger",
        color=ORANGE,
        ls="--",
        label_offset=(0.0, 0.12),
        bg=SOFT_BG,
    )

    # 5. MinIO <-> ETL (clean orthogonal route in gap between Col 2 and Col 3)
    gap_x = 7.46
    ax.plot([minio[0] + minio[2], gap_x, gap_x], [2.25, 2.25, 4.48], color=BLUE, lw=1.25, zorder=5)
    _arrow(ax, (gap_x, 4.48), (etl[0], 4.48), "", color=BLUE, lw=1.25)
    ax.text(
        gap_x,
        3.40,
        "Extract raw /\nSync Parquet",
        fontsize=6.1,
        color=BLUE,
        ha="center",
        va="center",
        zorder=6,
        bbox=dict(facecolor=SOFT_BG, edgecolor="none", alpha=0.95, pad=1.0),
    )

    # 6. Lookups -> ETL (clean dotted channel along bottom gap)
    ax.plot(
        [lkp[0] + lkp[2], 3.25, 3.25, 7.66, 7.66],
        [2.05, 2.05, 0.80, 0.80, 4.02],
        color=GREY,
        lw=1.0,
        ls=":",
        zorder=3,
    )
    _arrow(ax, (7.66, 4.02), (etl[0], 4.02), "", color=GREY, lw=1.0)
    ax.text(
        5.75,
        0.84,
        "Reference tables (ICD-9, drug classes, IDS_mapping)",
        fontsize=6.0,
        color=MUTED,
        ha="center",
        va="bottom",
        bbox=dict(facecolor=SOFT_BG, edgecolor="none", pad=0.5),
        zorder=4,
    )

    # 7. ETL -> PostgreSQL
    _arrow(
        ax,
        (pg[0] + pg[2] / 2, etl[1]),
        (pg[0] + pg[2] / 2, pg[1] + pg[3]),
        "COPY Star\n+ Audit",
        color=DARK_BLUE,
        label_pos=(pg[0] + pg[2] / 2 - 0.56, 3.46),
        va="center",
        bg=SOFT_BG,
    )

    # 8. ETL -> DuckDB
    _arrow(
        ax,
        (duck[0] + duck[2] / 2, etl[1]),
        (duck[0] + duck[2] / 2, duck[1] + duck[3]),
        "Sync\nDuckDB",
        color=BLUE,
        label_pos=(duck[0] + duck[2] / 2 + 0.50, 3.46),
        va="center",
        bg=SOFT_BG,
    )

    # 9. ETL -> Statistics & Viz
    _arrow(
        ax,
        (etl[0] + etl[2], 4.95),
        (stat[0], 4.95),
        "curated\nParquet",
        color=DARK_BLUE,
        label_offset=(0.0, 0.12),
        bg=SOFT_BG,
    )

    # 10. DuckDB -> Dashboard
    _arrow(
        ax,
        (duck[0] + duck[2], 2.10),
        (dash[0], 2.10),
        "Read-only\nOLAP",
        color=BLUE,
        label_offset=(0.0, 0.12),
        bg=SOFT_BG,
    )

    # 11. Statistics -> Dashboard
    _arrow(
        ax,
        (stat[0] + stat[2] / 2, stat[1]),
        (dash[0] + dash[2] / 2, dash[1] + dash[3]),
        "main_table.csv",
        color=DARK_BLUE,
        label_pos=(stat[0] + stat[2] / 2 + 0.72, 3.58),
        va="center",
        bg=SOFT_BG,
    )

    # --- Title & footer ----------------------------------------------------------------
    ax.set_title(
        "End-to-End System Architecture: Event-Driven ETL, Versioned Data Lake & Dual Star-Schema Warehouses",
        loc="left",
        fontsize=10.8,
        pad=8,
        color=DARK_BLUE,
    )
    footer(
        fig,
        "Blue: ETL & DuckDB analytics path; dark navy: versioned MinIO lake & PostgreSQL warehouse; orange dashed: event trigger/webhook & user delivery.\n"
        "Reproducible locally via `docker compose up --build -d` or `python run_all.py`; public dashboard hosted at hust-diabetes.streamlit.app.",
        y=0.08,
    )

    files = save_figure(fig, "fig00_system_overview")
    register(
        Entry(
            "Figure S1",
            "End-to-end system architecture (FastAPI, MinIO, ETL pipeline, PostgreSQL, DuckDB, Streamlit)",
            files,
            "docker-compose.yml, api/main.py, pipeline/etl_runner.py, dashboard/app.py",
            "101,766 raw encounters → 99,340 curated & warehouse encounters",
            "Lecturer, data engineering team, hospital stakeholders",
            "How do raw clinical CSVs flow through storage, validation, warehousing and analytics?",
            "Understand service boundaries, data lineage, and reproducibility of the full platform",
            "Main report",
            "3. System overview",
        )
    )
    print("Generated:", ", ".join(files))


def run() -> None:
    fig_system_overview()


if __name__ == "__main__":
    run()
