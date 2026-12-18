"""Pydantic request and response schemas for the Diabetes ETL Swagger API."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class UploadedObjectInfo(BaseModel):
    bucket: str
    object_key: str
    version_id: str | None = None
    etag: str | None = None
    sha256: str
    size_bytes: int
    row_count: int | None = None
    original_filename: str
    version_tag: str | None = None
    description: str | None = None
    uploaded_at: str
    manifest_key: str | None = None


class UploadSourceResponse(BaseModel):
    message: str
    diabetic_data: UploadedObjectInfo
    ids_mapping: UploadedObjectInfo | None = None


class SourceVersionItem(BaseModel):
    bucket: str
    object_key: str
    version_id: str | None = None
    is_latest: bool
    size_bytes: int | None = None
    etag: str | None = None
    last_modified: str | None = None
    sha256: str | None = None
    version_tag: str | None = None
    description: str | None = None
    original_filename: str | None = None
    row_count: int | None = None


class SourceVersionsResponse(BaseModel):
    bucket: str
    object_key: str
    total_versions: int
    versions: list[SourceVersionItem]


class TriggerETLRequest(BaseModel):
    version_id: str | None = Field(
        default=None,
        description=(
            "MinIO version_id of `raw/diabetic_data.csv` to process. "
            "Leave null to automatically process the latest uploaded version."
        ),
        examples=[None],
    )
    mapping_version_id: str | None = Field(
        default=None,
        description=(
            "Optional MinIO version_id of `raw/IDS_mapping.csv`. "
            "Defaults to latest in MinIO (or local fallback if not uploaded)."
        ),
        examples=[None],
    )
    run_async: bool = Field(
        default=False,
        description=(
            "If true, dispatches ETL as a background event and returns immediately "
            "with a run_id to poll via GET /api/v1/etl/runs/{run_id}. "
            "If false, runs synchronously and returns full load metrics."
        ),
    )
    sync_duckdb: bool = Field(
        default=True,
        description="Also rebuild data/warehouse.duckdb so the Streamlit dashboard stays synced.",
    )
    run_analysis: bool = Field(
        default=False,
        description="Also recompute results/main_table.csv and results/main_table.md.",
    )


class ETLRunRecord(BaseModel):
    run_id: str
    trigger_source: str
    minio_bucket: str
    data_object_key: str
    data_version_id: str | None = None
    mapping_object_key: str | None = None
    mapping_version_id: str | None = None
    status: Literal["PENDING", "RUNNING", "SUCCEEDED", "FAILED"] | str
    rows_raw: int | None = None
    rows_cleaned: int | None = None
    readmit_30_rate: float | None = None
    duckdb_synced: bool = False
    analysis_ran: bool = False
    started_at: str | None = None
    finished_at: str | None = None
    error_message: str | None = None


class TriggerETLResponse(BaseModel):
    message: str
    run: ETLRunRecord
    postgres_tables: dict[str, int] | None = None
    minio_artifacts: dict[str, Any] | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    minio: dict[str, Any]
    postgres: dict[str, Any]
