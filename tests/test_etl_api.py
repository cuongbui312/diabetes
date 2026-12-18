"""
Automated tests for the Diabetes ETL Swagger API, MinIO versioning flow, and ETL trigger.

Uses dependency overrides with an in-memory versioned MinIO fake and fake PostgreSQL
warehouse so the test suite runs fast with zero external services required.

Run: pytest tests/test_etl_api.py -v
"""
from __future__ import annotations

import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.main import app, get_orchestrator, get_storage, get_warehouse  # noqa: E402


SAMPLE_DIABETIC_CSV = (
    "encounter_id,patient_nbr,race,gender,age,weight,admission_type_id,"
    "discharge_disposition_id,admission_source_id,time_in_hospital,payer_code,"
    "medical_specialty,num_lab_procedures,num_procedures,num_medications,"
    "number_outpatient,number_emergency,number_inpatient,diag_1,diag_2,diag_3,"
    "number_diagnoses,max_glu_serum,A1Cresult,metformin,repaglinide,nateglinide,"
    "chlorpropamide,glimepiride,acetohexamide,glipizide,glyburide,tolbutamide,"
    "pioglitazone,rosiglitazone,acarbose,miglitol,troglitazone,tolazamide,"
    "examide,citoglipton,insulin,glyburide-metformin,glipizide-metformin,"
    "glimepiride-pioglitazone,metformin-rosiglitazone,metformin-pioglitazone,"
    "change,diabetesMed,readmitted\n"
    "1001,2001,Caucasian,Female,[60-70),?,1,1,7,3,MC,InternalMedicine,40,1,10,"
    "0,0,0,428,250.01,401,6,None,Norm,Steady,No,No,No,No,No,No,No,No,No,No,No,"
    "No,No,No,No,No,No,No,No,No,No,No,No,Yes,NO\n"
    "1002,2002,AfricanAmerican,Male,[70-80),?,1,1,7,5,MC,Cardiology,55,2,14,"
    "0,1,2,250.8,428,414,8,>200,>8,No,No,No,No,No,No,No,No,No,No,No,No,No,No,"
    "No,No,No,Up,No,No,No,No,No,Ch,Yes,<30\n"
).encode("utf-8")


class FakeVersionedMinIO:
    """In-memory versioned object store simulating MinIO bucket versioning."""

    def __init__(self) -> None:
        self.bucket = "diabetes-datalake"
        self.store: dict[str, list[dict[str, Any]]] = {}
        self._counter = 0

    def ensure_bucket_with_versioning(self) -> None:
        return None

    def check_health(self) -> dict[str, Any]:
        return {
            "endpoint": "fake-minio:9000",
            "bucket": self.bucket,
            "bucket_exists": True,
            "versioning": "Enabled",
        }

    def upload_source_bytes(
        self,
        data: bytes,
        object_name: str,
        original_filename: str,
        content_type: str = "text/csv",
        version_tag: str | None = None,
        description: str | None = None,
        extra_metadata: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        self._counter += 1
        version_id = f"v{self._counter:04d}"
        sha256 = hashlib.sha256(data).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        row_count = int(extra_metadata["row_count"]) if extra_metadata and "row_count" in extra_metadata else None
        entry = {
            "bucket": self.bucket,
            "object_key": object_name,
            "version_id": version_id,
            "etag": sha256[:32],
            "sha256": sha256,
            "size_bytes": len(data),
            "original_filename": original_filename,
            "version_tag": version_tag,
            "description": description,
            "uploaded_at": now,
            "last_modified": now,
            "row_count": row_count,
            "manifest_key": f"raw/manifests/manifest_{version_id}.json",
            "data": data,
        }
        self.store.setdefault(object_name, []).append(entry)
        return {k: v for k, v in entry.items() if k not in {"data", "last_modified"}}

    def list_versions(self, object_name: str) -> list[dict[str, Any]]:
        entries = list(reversed(self.store.get(object_name, [])))
        out = []
        for idx, item in enumerate(entries):
            out.append({
                "bucket": item["bucket"],
                "object_key": item["object_key"],
                "version_id": item["version_id"],
                "is_latest": idx == 0,
                "size_bytes": item["size_bytes"],
                "etag": item["etag"],
                "last_modified": item["last_modified"],
                "sha256": item["sha256"],
                "version_tag": item["version_tag"],
                "description": item["description"],
                "original_filename": item["original_filename"],
                "row_count": item["row_count"],
            })
        return out

    def object_exists(self, object_name: str, version_id: str | None = None) -> bool:
        entries = self.store.get(object_name, [])
        if not entries:
            return False
        if version_id is None:
            return True
        return any(e["version_id"] == version_id for e in entries)


class FakePostgresWarehouse:
    def __init__(self) -> None:
        self.runs: dict[str, dict[str, Any]] = {}
        self.loaded = False

    def check_health(self) -> dict[str, Any]:
        return {"database": "diabetes_dw", "connected": True, "fact_encounter_rows": 2 if self.loaded else 0}

    def create_etl_run(self, **kwargs: Any) -> dict[str, Any]:
        record = {
            **kwargs,
            "rows_raw": None,
            "rows_cleaned": None,
            "readmit_30_rate": None,
            "duckdb_synced": False,
            "analysis_ran": False,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error_message": None,
        }
        self.runs[kwargs["run_id"]] = record
        return record

    def get_etl_run(self, run_id: str) -> dict[str, Any] | None:
        return self.runs.get(run_id)

    def list_etl_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        return list(reversed(list(self.runs.values())))[:limit]

    def get_warehouse_summary(self) -> dict[str, Any]:
        if not self.loaded:
            return {"loaded": False}
        return {
            "loaded": True,
            "total_encounters": 2,
            "unique_patients": 2,
            "readmit_30_count": 1,
            "readmit_30_pct": 50.0,
        }


class FakeOrchestrator:
    def __init__(self, storage: FakeVersionedMinIO, warehouse: FakePostgresWarehouse) -> None:
        self.storage = storage
        self.warehouse = warehouse
        self._seq = 0

    def create_run_record(
        self,
        trigger_source: str = "api",
        version_id: str | None = None,
        mapping_version_id: str | None = None,
    ) -> dict[str, Any]:
        self._seq += 1
        run_id = f"run-{self._seq:04d}"
        return self.warehouse.create_etl_run(
            run_id=run_id,
            trigger_source=trigger_source,
            minio_bucket=self.storage.bucket,
            data_object_key="raw/diabetic_data.csv",
            data_version_id=version_id,
            mapping_object_key="raw/IDS_mapping.csv",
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
    ) -> dict[str, Any]:
        versions = self.storage.list_versions("raw/diabetic_data.csv")
        resolved = version_id or versions[0]["version_id"]
        rec = self.warehouse.runs[run_id]
        rec.update({
            "data_version_id": resolved,
            "status": "SUCCEEDED",
            "rows_raw": 2,
            "rows_cleaned": 2,
            "readmit_30_rate": 0.5,
            "duckdb_synced": sync_duckdb,
            "analysis_ran": run_analysis,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        })
        self.warehouse.loaded = True
        return {
            "run": rec,
            "postgres_tables": {"fact_encounter": 2, "dim_patient": 2},
            "minio_artifacts": {"curated/encounters.parquet": {"version_id": "v-curated-1"}},
        }


def make_client() -> tuple[TestClient, FakeVersionedMinIO, FakePostgresWarehouse]:
    storage = FakeVersionedMinIO()
    warehouse = FakePostgresWarehouse()
    orchestrator = FakeOrchestrator(storage, warehouse)

    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_warehouse] = lambda: warehouse
    app.dependency_overrides[get_orchestrator] = lambda: orchestrator
    return TestClient(app), storage, warehouse


def test_swagger_and_health() -> None:
    client, _, _ = make_client()
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    assert "/api/v1/sources/upload" in spec["paths"]
    assert "/api/v1/etl/trigger" in spec["paths"]
    assert "/api/v1/etl/webhook/minio" in spec["paths"]

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"


def test_upload_validation_rejects_bad_csv() -> None:
    client, _, _ = make_client()
    resp = client.post(
        "/api/v1/sources/upload",
        files={"file": ("bad.csv", b"col_a,col_b\n1,2\n", "text/csv")},
    )
    assert resp.status_code == 422
    assert "missing required columns" in resp.json()["detail"].lower()


def test_upload_versioning_and_etl_trigger_flow() -> None:
    client, _, _ = make_client()

    # Trigger before any upload -> 404
    resp_missing = client.post("/api/v1/etl/trigger", json={})
    assert resp_missing.status_code == 404

    # Upload version 1
    up1 = client.post(
        "/api/v1/sources/upload",
        files={"file": ("diabetic_data.csv", SAMPLE_DIABETIC_CSV, "text/csv")},
        data={"version_tag": "v1", "description": "Initial batch"},
    )
    assert up1.status_code == 201
    v1_id = up1.json()["diabetic_data"]["version_id"]
    assert up1.json()["diabetic_data"]["row_count"] == 2

    # Upload version 2
    up2 = client.post(
        "/api/v1/sources/upload",
        files={"file": ("diabetic_data.csv", SAMPLE_DIABETIC_CSV, "text/csv")},
        data={"version_tag": "v2", "description": "Second batch"},
    )
    assert up2.status_code == 201
    v2_id = up2.json()["diabetic_data"]["version_id"]
    assert v2_id != v1_id

    # List versions in MinIO (v2 should be latest)
    versions_resp = client.get("/api/v1/sources/versions")
    assert versions_resp.status_code == 200
    versions = versions_resp.json()["versions"]
    assert len(versions) == 2
    assert versions[0]["version_id"] == v2_id
    assert versions[0]["is_latest"] is True
    assert versions[1]["version_id"] == v1_id
    assert versions[1]["is_latest"] is False

    # Trigger ETL synchronously on explicit older version v1
    trig = client.post(
        "/api/v1/etl/trigger",
        json={"version_id": v1_id, "run_async": False, "sync_duckdb": True},
    )
    assert trig.status_code == 200
    body = trig.json()
    assert body["run"]["status"] == "SUCCEEDED"
    assert body["run"]["data_version_id"] == v1_id
    assert body["postgres_tables"]["fact_encounter"] == 2

    # Trigger ETL asynchronously via MinIO webhook for v2
    hook = client.post(
        "/api/v1/etl/webhook/minio",
        json={
            "Records": [
                {
                    "eventName": "s3:ObjectCreated:Put",
                    "s3": {"object": {"key": "raw/diabetic_data.csv", "versionId": v2_id}},
                }
            ]
        },
    )
    assert hook.status_code == 202
    assert len(hook.json()["triggered_runs"]) == 1
    hook_run_id = hook.json()["triggered_runs"][0]["run_id"]

    # Check ETL run status and SQL summary
    run_detail = client.get(f"/api/v1/etl/runs/{hook_run_id}")
    assert run_detail.status_code == 200
    assert run_detail.json()["status"] == "SUCCEEDED"
    assert run_detail.json()["data_version_id"] == v2_id

    summary = client.get("/api/v1/warehouse/summary")
    assert summary.status_code == 200
    assert summary.json()["loaded"] is True
    assert summary.json()["total_encounters"] == 2
