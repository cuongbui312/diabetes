"""
Event-driven ETL orchestrator: MinIO (versioned raw data) -> Transform -> SQL (PostgreSQL + DuckDB).

Called by:
  - FastAPI trigger endpoint (`POST /api/v1/etl/trigger`)
  - MinIO webhook endpoint   (`POST /api/v1/etl/webhook/minio`)
  - CLI                      (`python pipeline/etl_runner.py [--version-id <id>]`)

Stages:
  1. Extract  : download the requested (or latest) version of `raw/diabetic_data.csv`
                and `raw/IDS_mapping.csv` from MinIO into `data/raw/`.
  2. Transform: run pipeline steps 01 (profile), 02 (integrate), 03 (clean),
                04 (quality + pandera validation), and 06 (feature engineering).
  3. Lake sync: upload processed `cleaned/*.parquet` and `curated/encounters.parquet`
                back into MinIO with version lineage metadata.
  4. Load SQL : bulk-load the star schema into PostgreSQL (`fact_encounter`,
                `dim_*`, `bridge_*`) and optionally sync `data/warehouse.duckdb`
                for the Streamlit dashboard.
  5. Audit    : record full run status, MinIO version IDs, row counts, and errors
                in PostgreSQL `etl_run`.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

PIPELINE_DIR = Path(__file__).resolve().parent
ROOT_DIR = PIPELINE_DIR.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from common import (  # noqa: E402
    CLEAN_FILE,
    CURATED_FILE,
    DECODED_FILE,
    RAW_DATA_FILE,
    RAW_MAPPING_FILE,
    make_output_folders,
)
from load_postgres import PostgresWarehouse  # noqa: E402
from minio_storage import (  # noqa: E402
    RAW_DATA_OBJECT,
    RAW_MAPPING_OBJECT,
    MinIOStorage,
)

# Guard against concurrent ETL runs mutating shared staging files simultaneously.
_ETL_LOCK = threading.Lock()


def _run_script_main(script_path: Path) -> None:
    """Import a pipeline or analysis script by path and execute its main()."""
    spec = importlib.util.spec_from_file_location(script_path.stem, script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load script: {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()


class ETLOrchestrator:
    """Coordinates Extract (MinIO) -> Transform (pipeline) -> Load (PostgreSQL + DuckDB)."""

    def __init__(
        self,
        storage: MinIOStorage | None = None,
        warehouse: PostgresWarehouse | None = None,
    ) -> None:
        self.storage = storage or MinIOStorage()
        self.warehouse = warehouse or PostgresWarehouse()

    def create_run_record(
        self,
        trigger_source: str = "api",
        version_id: str | None = None,
        mapping_version_id: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        run_id = run_id or uuid.uuid4().hex
        return self.warehouse.create_etl_run(
            run_id=run_id,
            trigger_source=trigger_source,
            minio_bucket=self.storage.bucket,
            data_object_key=RAW_DATA_OBJECT,
            data_version_id=version_id,
            mapping_object_key=RAW_MAPPING_OBJECT,
            mapping_version_id=mapping_version_id,
            status="PENDING",
        )

    def execute_run(
        self,
        run_id: str,
        version_id: str | None = None,
        mapping_version_id: str | None = None,
        sync_duckdb: bool = True,
        run_analysis: bool = False,
        upload_processed_to_minio: bool = True,
    ) -> dict[str, Any]:
        """Run the complete ETL pipeline for an existing run_id and update its audit record."""
        with _ETL_LOCK:
            self.warehouse.update_etl_run(run_id, status="RUNNING")
            try:
                make_output_folders()

                # --- 1. EXTRACT from MinIO (specific version or latest) ---
                data_dl = self.storage.download_version(
                    RAW_DATA_OBJECT, RAW_DATA_FILE, version_id=version_id
                )
                resolved_data_version = data_dl["version_id"]

                resolved_mapping_version: str | None = None
                if self.storage.object_exists(RAW_MAPPING_OBJECT, version_id=mapping_version_id):
                    map_dl = self.storage.download_version(
                        RAW_MAPPING_OBJECT, RAW_MAPPING_FILE, version_id=mapping_version_id
                    )
                    resolved_mapping_version = map_dl["version_id"]
                elif not RAW_MAPPING_FILE.exists():
                    raise FileNotFoundError(
                        "IDS_mapping.csv was not found in MinIO or local data/raw/. "
                        "Upload it via POST /api/v1/sources/upload."
                    )

                self.warehouse.update_etl_run(
                    run_id,
                    data_version_id=resolved_data_version,
                    mapping_version_id=resolved_mapping_version,
                )

                rows_raw = sum(1 for _ in RAW_DATA_FILE.open("rb")) - 1

                # --- 2. TRANSFORM (Profile -> Integrate -> Clean -> Quality -> Features) ---
                for step_name in (
                    "01_profile.py",
                    "02_integrate.py",
                    "03_clean.py",
                    "04_quality.py",
                    "06_features.py",
                ):
                    print(f"\n[ETL {run_id[:8]}] Running pipeline/{step_name} ...")
                    _run_script_main(PIPELINE_DIR / step_name)

                # --- 3. SYNC processed lake zones back to MinIO ---
                lake_artifacts: dict[str, Any] = {}
                if upload_processed_to_minio:
                    lineage = {
                        "etl_run_id": run_id,
                        "source_version_id": resolved_data_version or "latest",
                    }
                    for local_path, object_key in (
                        (DECODED_FILE, "cleaned/encounters_decoded.parquet"),
                        (CLEAN_FILE, "cleaned/encounters_clean.parquet"),
                        (CURATED_FILE, "curated/encounters.parquet"),
                    ):
                        lake_artifacts[object_key] = self.storage.upload_file(
                            local_path,
                            object_key,
                            content_type="application/octet-stream",
                            metadata=lineage,
                        )

                # --- 4. LOAD into PostgreSQL Star Schema ---
                clean_df = pd.read_parquet(CLEAN_FILE)
                pg_result = self.warehouse.load_star_schema(clean_df)

                # --- 5. OPTIONAL: Sync DuckDB star schema for Streamlit dashboard ---
                if sync_duckdb:
                    print(f"\n[ETL {run_id[:8]}] Syncing DuckDB star schema (05_load_star.py) ...")
                    _run_script_main(PIPELINE_DIR / "05_load_star.py")

                # --- 6. OPTIONAL: Recompute statistical main_table ---
                if run_analysis:
                    print(f"\n[ETL {run_id[:8]}] Running analysis/main_table.py ...")
                    _run_script_main(ROOT_DIR / "analysis" / "main_table.py")

                updated = self.warehouse.update_etl_run(
                    run_id,
                    status="SUCCEEDED",
                    rows_raw=rows_raw,
                    rows_cleaned=pg_result["fact_rows"],
                    readmit_30_rate=pg_result["readmit_30_rate"],
                    duckdb_synced=sync_duckdb,
                    analysis_ran=run_analysis,
                    finished_at=datetime.now(timezone.utc),
                    error_message=None,
                )
                return {
                    "run": updated,
                    "postgres_tables": pg_result["tables"],
                    "minio_artifacts": lake_artifacts,
                }

            except Exception as exc:
                self.warehouse.update_etl_run(
                    run_id,
                    status="FAILED",
                    finished_at=datetime.now(timezone.utc),
                    error_message=f"{type(exc).__name__}: {exc}",
                )
                raise

    def trigger_sync(
        self,
        trigger_source: str = "api",
        version_id: str | None = None,
        mapping_version_id: str | None = None,
        sync_duckdb: bool = True,
        run_analysis: bool = False,
    ) -> dict[str, Any]:
        """Convenience helper: create an audit record and execute immediately."""
        record = self.create_run_record(
            trigger_source=trigger_source,
            version_id=version_id,
            mapping_version_id=mapping_version_id,
        )
        return self.execute_run(
            run_id=record["run_id"],
            version_id=version_id,
            mapping_version_id=mapping_version_id,
            sync_duckdb=sync_duckdb,
            run_analysis=run_analysis,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Diabetes ETL from MinIO to SQL.")
    parser.add_argument("--version-id", default=None, help="MinIO version_id for raw/diabetic_data.csv")
    parser.add_argument("--mapping-version-id", default=None, help="MinIO version_id for raw/IDS_mapping.csv")
    parser.add_argument("--no-duckdb", action="store_true", help="Skip syncing data/warehouse.duckdb")
    parser.add_argument("--with-analysis", action="store_true", help="Also recompute analysis/main_table.py")
    args = parser.parse_args()

    orchestrator = ETLOrchestrator()
    result = orchestrator.trigger_sync(
        trigger_source="cli",
        version_id=args.version_id,
        mapping_version_id=args.mapping_version_id,
        sync_duckdb=not args.no_duckdb,
        run_analysis=args.with_analysis,
    )
    run = result["run"]
    print(
        f"\nETL run {run['run_id']} SUCCEEDED: "
        f"{run['rows_raw']:,} raw -> {run['rows_cleaned']:,} cleaned rows "
        f"(readmit_30 = {run['readmit_30_rate']:.2%})."
    )


if __name__ == "__main__":
    main()
