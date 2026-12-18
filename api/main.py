"""
FastAPI Swagger service for the Diabetes 130-US Hospitals ETL pipeline.

Endpoints:
  - GET  /docs                        : Interactive Swagger UI
  - GET  /health                      : Service, MinIO, and PostgreSQL health check
  - POST /api/v1/sources/upload       : Upload raw data source CSV(s) and save a new version in MinIO
  - GET  /api/v1/sources/versions     : List all stored versions in MinIO
  - POST /api/v1/etl/trigger          : Trigger ETL event to extract from MinIO, transform, and load to SQL
  - POST /api/v1/etl/webhook/minio    : S3/MinIO bucket notification event webhook (ObjectCreated)
  - GET  /api/v1/etl/runs             : List ETL execution history from PostgreSQL
  - GET  /api/v1/etl/runs/{run_id}    : Inspect a single ETL run status and metrics
  - GET  /api/v1/warehouse/summary    : Query PostgreSQL star schema to verify loaded SQL data

Run locally:
  uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
"""
from __future__ import annotations

import csv
import io
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote_plus

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from minio.error import S3Error

ROOT_DIR = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT_DIR / "pipeline"
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from api.schemas import (  # noqa: E402
    ETLRunRecord,
    HealthResponse,
    SourceVersionItem,
    SourceVersionsResponse,
    TriggerETLRequest,
    TriggerETLResponse,
    UploadedObjectInfo,
    UploadSourceResponse,
)
from etl_runner import ETLOrchestrator  # noqa: E402
from load_postgres import PostgresWarehouse  # noqa: E402
from minio_storage import (  # noqa: E402
    RAW_DATA_OBJECT,
    RAW_MAPPING_OBJECT,
    MinIOStorage,
)

# Minimum required columns to accept an uploaded diabetic_data.csv file
REQUIRED_DIABETIC_COLUMNS = {
    "encounter_id",
    "patient_nbr",
    "race",
    "gender",
    "age",
    "admission_type_id",
    "discharge_disposition_id",
    "admission_source_id",
    "time_in_hospital",
    "num_lab_procedures",
    "num_procedures",
    "num_medications",
    "number_outpatient",
    "number_emergency",
    "number_inpatient",
    "diag_1",
    "diag_2",
    "diag_3",
    "number_diagnoses",
    "max_glu_serum",
    "A1Cresult",
    "change",
    "diabetesMed",
    "readmitted",
}


def get_storage() -> MinIOStorage:
    return MinIOStorage()


def get_warehouse() -> PostgresWarehouse:
    return PostgresWarehouse()


def get_orchestrator(
    storage: MinIOStorage = Depends(get_storage),
    warehouse: PostgresWarehouse = Depends(get_warehouse),
) -> ETLOrchestrator:
    return ETLOrchestrator(storage=storage, warehouse=warehouse)


def validate_diabetic_csv(raw_bytes: bytes) -> int:
    """Validate CSV structure, required columns, and return data row count."""
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"CSV must be UTF-8 encoded: {exc}") from exc

    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        raise HTTPException(status_code=400, detail="CSV file is missing a header row.")

    missing = sorted(REQUIRED_DIABETIC_COLUMNS - set(header))
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"CSV is missing required columns: {', '.join(missing)}",
        )

    row_count = sum(1 for row in reader if row)
    if row_count == 0:
        raise HTTPException(status_code=422, detail="CSV contains a header but zero data rows.")
    return row_count


def validate_ids_mapping_csv(raw_bytes: bytes) -> int:
    """Validate that IDS_mapping.csv contains the expected ID lookup sections."""
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded IDS_mapping.csv is empty.")
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"IDS_mapping.csv must be UTF-8: {exc}") from exc

    required_headers = (
        "admission_type_id",
        "discharge_disposition_id",
        "admission_source_id",
    )
    missing = [h for h in required_headers if h not in text]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"IDS_mapping.csv is missing lookup section(s): {', '.join(missing)}",
        )
    return len([line for line in text.splitlines() if line.strip()])


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Best-effort bootstrap of MinIO versioned bucket and PostgreSQL audit table."""
    try:
        get_storage().ensure_bucket_with_versioning()
    except Exception as exc:
        print(f"[startup] MinIO bootstrap deferred: {exc}")
    try:
        get_warehouse().ensure_audit_table()
    except Exception as exc:
        print(f"[startup] PostgreSQL bootstrap deferred: {exc}")
    yield


app = FastAPI(
    title="Diabetes Readmission ETL Pipeline API",
    version="1.0.0",
    description=(
        "End-to-end ETL API for the **Diabetes 130-US Hospitals** capstone project.\n\n"
        "### Workflow\n"
        "1. **Upload source CSV** via `POST /api/v1/sources/upload` → validated and saved as an "
        "immutable **MinIO object version** (bucket versioning enabled).\n"
        "2. **Inspect versions** via `GET /api/v1/sources/versions`.\n"
        "3. **Trigger ETL event** via `POST /api/v1/etl/trigger` (or MinIO webhook "
        "`POST /api/v1/etl/webhook/minio`) → extracts the selected version from MinIO, runs "
        "profiling, integration, cleaning, Pandera quality checks, and feature engineering, "
        "uploads cleaned/curated Parquet zones back to MinIO, and loads the Star Schema into "
        "**PostgreSQL** (and keeps **DuckDB** synced for Streamlit).\n"
        "4. **Verify SQL data** via `GET /api/v1/warehouse/summary` and `GET /api/v1/etl/runs`."
    ),
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
@app.get("/health", response_model=HealthResponse, tags=["Health"])
def health_check(
    storage: MinIOStorage = Depends(get_storage),
    warehouse: PostgresWarehouse = Depends(get_warehouse),
) -> HealthResponse:
    """Check connectivity to MinIO (including bucket versioning) and PostgreSQL."""
    ok = True
    try:
        minio_status = storage.check_health()
    except Exception as exc:
        ok = False
        minio_status = {"connected": False, "error": str(exc)}

    try:
        pg_status = warehouse.check_health()
    except Exception as exc:
        ok = False
        pg_status = {"connected": False, "error": str(exc)}

    return HealthResponse(
        status="ok" if ok else "degraded",
        minio=minio_status,
        postgres=pg_status,
    )


# ---------------------------------------------------------------------------
# 1. Data Source Ingestion (Swagger Upload -> Versioned MinIO)
# ---------------------------------------------------------------------------
@app.post(
    "/api/v1/sources/upload",
    response_model=UploadSourceResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["1. Data Source Ingestion (MinIO)"],
    summary="Upload raw CSV data source and save a new version in MinIO",
)
async def upload_data_source(
    file: UploadFile = File(
        ...,
        description="Primary dataset CSV (`diabetic_data.csv`).",
    ),
    ids_mapping: UploadFile | None = File(
        default=None,
        description="Optional lookup CSV (`IDS_mapping.csv`). If omitted, uses latest version in MinIO or local default.",
    ),
    version_tag: str | None = Form(
        default=None,
        description="Optional human-readable tag for this version (e.g., `v1.0`, `2026-batch-1`).",
    ),
    description: str | None = Form(
        default=None,
        description="Optional note describing this upload.",
    ),
    storage: MinIOStorage = Depends(get_storage),
) -> UploadSourceResponse:
    """
    Submit and upload the raw CSV data source from Swagger UI.

    - Validates CSV structure and required diabetes dataset columns.
    - Enables MinIO bucket versioning if not already enabled.
    - Stores `raw/diabetic_data.csv` (and optional `raw/IDS_mapping.csv`) in MinIO,
      producing a new immutable `version_id` and JSON manifest.
    """
    raw_bytes = await file.read()
    row_count = validate_diabetic_csv(raw_bytes)

    try:
        data_record = storage.upload_source_bytes(
            data=raw_bytes,
            object_name=RAW_DATA_OBJECT,
            original_filename=file.filename or "diabetic_data.csv",
            content_type=file.content_type or "text/csv",
            version_tag=version_tag,
            description=description,
            extra_metadata={"row_count": str(row_count)},
        )
        data_record["row_count"] = row_count

        mapping_record: dict[str, Any] | None = None
        if ids_mapping is not None and ids_mapping.filename:
            map_bytes = await ids_mapping.read()
            map_lines = validate_ids_mapping_csv(map_bytes)
            mapping_record = storage.upload_source_bytes(
                data=map_bytes,
                object_name=RAW_MAPPING_OBJECT,
                original_filename=ids_mapping.filename,
                content_type=ids_mapping.content_type or "text/csv",
                version_tag=version_tag,
                description=description,
                extra_metadata={"row_count": str(map_lines)},
            )
            mapping_record["row_count"] = map_lines
    except S3Error as exc:
        raise HTTPException(status_code=502, detail=f"MinIO upload failed: {exc}") from exc

    return UploadSourceResponse(
        message="Data source uploaded and versioned in MinIO successfully.",
        diabetic_data=UploadedObjectInfo(**data_record),
        ids_mapping=UploadedObjectInfo(**mapping_record) if mapping_record else None,
    )


@app.get(
    "/api/v1/sources/versions",
    response_model=SourceVersionsResponse,
    tags=["1. Data Source Ingestion (MinIO)"],
    summary="List saved source file versions in MinIO",
)
def list_source_versions(
    source: Literal["diabetic_data", "ids_mapping"] = Query(
        default="diabetic_data",
        description="Which versioned raw source object to list.",
    ),
    storage: MinIOStorage = Depends(get_storage),
) -> SourceVersionsResponse:
    """Return all MinIO object versions (newest first) for the chosen raw source file."""
    object_key = RAW_DATA_OBJECT if source == "diabetic_data" else RAW_MAPPING_OBJECT
    try:
        versions = storage.list_versions(object_key)
    except S3Error as exc:
        raise HTTPException(status_code=502, detail=f"MinIO listing failed: {exc}") from exc

    return SourceVersionsResponse(
        bucket=storage.bucket,
        object_key=object_key,
        total_versions=len(versions),
        versions=[SourceVersionItem(**v) for v in versions],
    )


# ---------------------------------------------------------------------------
# 2. ETL Trigger & Event Endpoints (MinIO -> Transform -> SQL)
# ---------------------------------------------------------------------------
@app.post(
    "/api/v1/etl/trigger",
    response_model=TriggerETLResponse,
    tags=["2. ETL Trigger & Events (MinIO -> SQL)"],
    summary="Trigger ETL event to process data from MinIO and load into SQL",
)
def trigger_etl(
    payload: TriggerETLRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    orchestrator: ETLOrchestrator = Depends(get_orchestrator),
) -> TriggerETLResponse:
    """
    Trigger an ETL event from MinIO to PostgreSQL (+ optional DuckDB sync).

    - **Extract**: downloads `raw/diabetic_data.csv` at `version_id` (or latest) from MinIO.
    - **Transform**: runs profiling, IDS/ICD-9/drug integration, R1–R6 cleaning,
      Pandera quality validation, and feature engineering.
    - **Lake sync**: saves cleaned & curated Parquet artifacts back into MinIO.
    - **Load SQL**: bulk-loads the star schema into PostgreSQL (`fact_encounter`,
      `dim_*`, `bridge_*`) and syncs `data/warehouse.duckdb` if `sync_duckdb=true`.
    """
    if not orchestrator.storage.object_exists(RAW_DATA_OBJECT, version_id=payload.version_id):
        raise HTTPException(
            status_code=404,
            detail=(
                f"Object '{RAW_DATA_OBJECT}' (version_id={payload.version_id or 'latest'}) "
                "was not found in MinIO. Upload a source file via POST /api/v1/sources/upload first."
            ),
        )

    record = orchestrator.create_run_record(
        trigger_source="api",
        version_id=payload.version_id,
        mapping_version_id=payload.mapping_version_id,
    )

    if payload.run_async:
        background_tasks.add_task(
            orchestrator.execute_run,
            run_id=record["run_id"],
            version_id=payload.version_id,
            mapping_version_id=payload.mapping_version_id,
            sync_duckdb=payload.sync_duckdb,
            run_analysis=payload.run_analysis,
        )
        response.status_code = status.HTTP_202_ACCEPTED
        return TriggerETLResponse(
            message=(
                "ETL event accepted and running in background. "
                f"Poll GET /api/v1/etl/runs/{record['run_id']} for status."
            ),
            run=ETLRunRecord(**record),
        )

    try:
        result = orchestrator.execute_run(
            run_id=record["run_id"],
            version_id=payload.version_id,
            mapping_version_id=payload.mapping_version_id,
            sync_duckdb=payload.sync_duckdb,
            run_analysis=payload.run_analysis,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"ETL run {record['run_id']} failed: {exc}",
        ) from exc

    return TriggerETLResponse(
        message="ETL completed: data extracted from MinIO, transformed, and saved to SQL.",
        run=ETLRunRecord(**result["run"]),
        postgres_tables=result["postgres_tables"],
        minio_artifacts=result["minio_artifacts"],
    )


@app.post(
    "/api/v1/etl/webhook/minio",
    status_code=status.HTTP_202_ACCEPTED,
    tags=["2. ETL Trigger & Events (MinIO -> SQL)"],
    summary="MinIO S3 event notification webhook (auto-trigger on raw upload)",
)
def minio_event_webhook(
    event: dict[str, Any],
    background_tasks: BackgroundTasks,
    orchestrator: ETLOrchestrator = Depends(get_orchestrator),
) -> dict[str, Any]:
    """
    Accepts standard MinIO/S3 bucket notification payloads (`Records[].s3.object`).
    When `raw/diabetic_data.csv` is created, queues a background ETL run for that exact `versionId`.
    """
    records = event.get("Records") or []
    triggered: list[dict[str, Any]] = []

    for rec in records:
        event_name = str(rec.get("eventName", ""))
        obj = rec.get("s3", {}).get("object", {})
        key = unquote_plus(str(obj.get("key", "")))
        version_id = obj.get("versionId")

        if "ObjectCreated" in event_name and key == RAW_DATA_OBJECT:
            run_rec = orchestrator.create_run_record(
                trigger_source="webhook",
                version_id=version_id,
            )
            background_tasks.add_task(
                orchestrator.execute_run,
                run_id=run_rec["run_id"],
                version_id=version_id,
                sync_duckdb=True,
                run_analysis=False,
            )
            triggered.append({"run_id": run_rec["run_id"], "version_id": version_id})

    return {
        "received_records": len(records),
        "triggered_runs": triggered,
    }


@app.get(
    "/api/v1/etl/runs",
    response_model=list[ETLRunRecord],
    tags=["2. ETL Trigger & Events (MinIO -> SQL)"],
    summary="List recent ETL runs recorded in PostgreSQL",
)
def list_etl_runs(
    limit: int = Query(default=20, ge=1, le=200),
    warehouse: PostgresWarehouse = Depends(get_warehouse),
) -> list[ETLRunRecord]:
    runs = warehouse.list_etl_runs(limit=limit)
    return [ETLRunRecord(**r) for r in runs]


@app.get(
    "/api/v1/etl/runs/{run_id}",
    response_model=ETLRunRecord,
    tags=["2. ETL Trigger & Events (MinIO -> SQL)"],
    summary="Get status and metrics of a specific ETL run",
)
def get_etl_run(
    run_id: str,
    warehouse: PostgresWarehouse = Depends(get_warehouse),
) -> ETLRunRecord:
    run = warehouse.get_etl_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"ETL run '{run_id}' not found.")
    return ETLRunRecord(**run)


# ---------------------------------------------------------------------------
# 3. SQL Warehouse Verification
# ---------------------------------------------------------------------------
@app.get(
    "/api/v1/warehouse/summary",
    tags=["3. SQL Warehouse Verification"],
    summary="Query PostgreSQL star schema summary (readmission rates & row counts)",
)
def warehouse_summary(
    warehouse: PostgresWarehouse = Depends(get_warehouse),
) -> dict[str, Any]:
    """Run live OLAP summary queries on the PostgreSQL star schema to verify loaded data."""
    try:
        return warehouse.get_warehouse_summary()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"PostgreSQL query failed: {exc}") from exc
