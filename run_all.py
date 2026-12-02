"""
Run the whole project end to end, from data/raw/ to the figures.

    python run_all.py            # everything
    python run_all.py pipeline   # only one part: pipeline | analysis | viz

Each step is a separate script, run in order; the runner stops at the first error.
The dashboard is started separately:  streamlit run dashboard/app.py
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

STEPS = {
    "pipeline": [                      # Pair A — data engineering
        "pipeline/00_download.py",     # skipped when data/raw/ already has the files
        "pipeline/01_profile.py",
        "pipeline/02_integrate.py",
        "pipeline/03_clean.py",
        "pipeline/04_quality.py",
        "pipeline/05_load_star.py",
        "pipeline/06_features.py",
    ],
    "analysis": [                      # Pair B — statistics
        "analysis/01_sample_size.py",
        "analysis/02_descriptive_tests.py",
        "analysis/03_regression.py",
        "analysis/04_missing_data.py",
        "analysis/05_correlated_data.py",
        "analysis/06_treatment_effect.py",
        "analysis/07_risk_model.py",
    ],
    "viz": [                           # Pair C — charts
        "viz/make_charts.py",
    ],
}


def main() -> None:
    parts = sys.argv[1:] or list(STEPS)
    for part in parts:
        for script in STEPS[part]:
            print(f"\n=== {script} ===", flush=True)
            start = time.time()
            subprocess.run([sys.executable, "-W", "ignore", str(ROOT / script)], check=True, cwd=ROOT)
            print(f"--- done in {time.time() - start:.0f}s")
    print("\nAll steps finished. Start the dashboard with:  streamlit run dashboard/app.py")


if __name__ == "__main__":
    main()
