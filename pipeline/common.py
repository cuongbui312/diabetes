"""
Shared settings and small helper functions for the whole project.

Every script (pipeline, analysis, viz, dashboard) imports its paths and
constants from here, so a folder name or a rule is defined in ONE place only.

Nothing in this file reads or writes data by itself.
"""
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# 1. Folder layout (data lake zones + output folders)
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]          # the project folder

RAW_DIR = ROOT / "data" / "raw"           # original files, never modified
CLEANED_DIR = ROOT / "data" / "cleaned"   # typed + decoded Parquet
CURATED_DIR = ROOT / "data" / "curated"   # analysis-ready Parquet
WAREHOUSE_PATH = ROOT / "data" / "warehouse.duckdb"   # star schema (OLAP)

LOOKUP_DIR = ROOT / "pipeline" / "lookups"   # small reference tables we built
DOCS_DIR = ROOT / "docs"
QUALITY_DIR = DOCS_DIR / "quality"           # profiling + quality reports
RESULTS_DIR = ROOT / "results"               # Pair B output CSVs
FIGURES_DIR = ROOT / "viz" / "figures"       # Pair C static charts

# Input files
RAW_DATA_FILE = RAW_DIR / "diabetic_data.csv"
RAW_MAPPING_FILE = RAW_DIR / "IDS_mapping.csv"

# Files produced by the pipeline (one per step)
DECODED_FILE = CLEANED_DIR / "encounters_decoded.parquet"   # step 02
CLEAN_FILE = CLEANED_DIR / "encounters_clean.parquet"       # step 03
CURATED_FILE = CURATED_DIR / "encounters.parquet"           # step 06

# ---------------------------------------------------------------------------
# 2. Project rules (see CLAUDE.md "Key data decisions")
# ---------------------------------------------------------------------------
RANDOM_SEED = 42

# The raw file writes a missing value as a question mark.
MISSING_MARKER = "?"

# Discharge dispositions meaning the patient died or went to hospice.
# These patients cannot be readmitted, so they are removed.
#   11 Expired, 13 Hospice/home, 14 Hospice/medical facility,
#   19-21 Expired (Medicaid hospice variants)
EXCLUDED_DISCHARGE_IDS = [11, 13, 14, 19, 20, 21]

# The 23 medication columns, in the order they appear in the raw file.
# Each holds "No" (not prescribed), "Steady", "Up" (dose increased) or "Down".
MEDICATION_COLUMNS = [
    "metformin", "repaglinide", "nateglinide", "chlorpropamide",
    "glimepiride", "acetohexamide", "glipizide", "glyburide", "tolbutamide",
    "pioglitazone", "rosiglitazone", "acarbose", "miglitol", "troglitazone",
    "tolazamide", "examide", "citoglipton", "insulin",
    "glyburide-metformin", "glipizide-metformin", "glimepiride-pioglitazone",
    "metformin-rosiglitazone", "metformin-pioglitazone",
]

# Ordered age bands as written in the raw file.
AGE_BANDS = ["[0-10)", "[10-20)", "[20-30)", "[30-40)", "[40-50)",
             "[50-60)", "[60-70)", "[70-80)", "[80-90)", "[90-100)"]


# ---------------------------------------------------------------------------
# 3. Helpers
# ---------------------------------------------------------------------------
def make_output_folders() -> None:
    """Create every output folder if it does not exist yet."""
    for folder in [CLEANED_DIR, CURATED_DIR, QUALITY_DIR, RESULTS_DIR, FIGURES_DIR]:
        folder.mkdir(parents=True, exist_ok=True)


def read_ids_mapping() -> dict[str, pd.DataFrame]:
    """
    Split IDS_mapping.csv into its three lookup tables.

    The file stacks three small tables on top of each other, separated by an
    empty line (",").  Each table starts with its own header row:

        admission_type_id,description
        1,Emergency
        ...
        ,                                    <- separator
        discharge_disposition_id,description
        ...

    Returns a dict such as {"admission_type_id": DataFrame(id, description)}.
    """
    tables: dict[str, list[tuple[int, str]]] = {}
    current_table = None

    lines = RAW_MAPPING_FILE.read_text(encoding="utf-8").splitlines()
    for line in lines:
        # Split only on the FIRST comma: some descriptions contain commas.
        first, _, rest = line.partition(",")
        first = first.strip()
        description = rest.strip().strip('"').strip()

        if first == "":                       # separator line -> table ends
            current_table = None
        elif not first.isdigit():             # header line -> new table starts
            current_table = first
            tables[current_table] = []
        else:                                 # data line -> (id, description)
            tables[current_table].append((int(first), description))

    return {
        name: pd.DataFrame(rows, columns=["id", "description"])
        for name, rows in tables.items()
    }


def wilson_ci(successes, n, z: float = 1.96):
    """
    95% Wilson confidence interval for a proportion (e.g. a readmission rate).

    Works on single numbers or on pandas Series.  The Wilson interval behaves
    better than the simple "p +/- 1.96*SE" interval for small groups.
    Returns (low, high).
    """
    import numpy as np

    successes = np.asarray(successes, dtype=float)
    n = np.asarray(n, dtype=float)
    p = successes / n
    denominator = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denominator
    half_width = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denominator
    return centre - half_width, centre + half_width
