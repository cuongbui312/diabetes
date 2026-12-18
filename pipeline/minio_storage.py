"""
MinIO versioned object-storage client for the Diabetes ETL data lake.

Manages three data-lake zones inside a versioned MinIO bucket:
  - raw/      : versioned uploaded source CSVs (diabetic_data.csv, IDS_mapping.csv)
                + JSON manifests recording upload metadata
  - cleaned/  : typed, decoded, and cleaned Parquet outputs (steps 02 & 03)
  - curated/  : analysis-ready Parquet table (step 06)

MinIO bucket versioning is enabled automatically on startup, so every upload of
`raw/diabetic_data.csv` gets a unique, immutable MinIO `version_id` that can be
listed and selectively reprocessed by the ETL trigger endpoint.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from minio import Minio
from minio.commonconfig import ENABLED
from minio.error import S3Error
from minio.versioningconfig import VersioningConfig

RAW_DATA_OBJECT = "raw/diabetic_data.csv"
RAW_MAPPING_OBJECT = "raw/IDS_mapping.csv"


@dataclass(frozen=True)
class MinIOConfig:
    endpoint: str
    access_key: str
    secret_key: str
    bucket: str
    secure: bool = False

    @classmethod
    def from_env(cls) -> "MinIOConfig":
        return cls(
            endpoint=os.getenv("MINIO_ENDPOINT", "localhost:9000"),
            access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
            secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
            bucket=os.getenv("MINIO_BUCKET", "diabetes-datalake"),
            secure=os.getenv("MINIO_SECURE", "false").lower() in {"1", "true", "yes"},
        )


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class MinIOStorage:
    """Thin, version-aware wrapper around the MinIO Python client."""

    def __init__(self, config: MinIOConfig | None = None, client: Minio | None = None) -> None:
        self.config = config or MinIOConfig.from_env()
        self.client = client or Minio(
            self.config.endpoint,
            access_key=self.config.access_key,
            secret_key=self.config.secret_key,
            secure=self.config.secure,
        )

    @property
    def bucket(self) -> str:
        return self.config.bucket

    def ensure_bucket_with_versioning(self) -> None:
        """Create the data-lake bucket if needed and enable object versioning."""
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)
        versioning = self.client.get_bucket_versioning(self.bucket)
        if not versioning or versioning.status != ENABLED:
            self.client.set_bucket_versioning(self.bucket, VersioningConfig(ENABLED))

    def check_health(self) -> dict[str, Any]:
        """Verify connectivity and versioning status for /health."""
        exists = self.client.bucket_exists(self.bucket)
        versioning_status = None
        if exists:
            cfg = self.client.get_bucket_versioning(self.bucket)
            versioning_status = cfg.status if cfg else None
        return {
            "endpoint": self.config.endpoint,
            "bucket": self.bucket,
            "bucket_exists": exists,
            "versioning": versioning_status,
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
        """
        Upload raw source bytes to MinIO under a versioned object key.

        Returns the MinIO version_id, etag, sha256, size, and upload timestamp.
        """
        self.ensure_bucket_with_versioning()
        sha256 = compute_sha256(data)
        uploaded_at = datetime.now(timezone.utc).isoformat()

        metadata: dict[str, str] = {
            "sha256": sha256,
            "original_filename": quote(original_filename, safe="._-"),
            "uploaded_at": uploaded_at,
        }
        if version_tag:
            metadata["version_tag"] = quote(version_tag, safe="._- ")
        if description:
            metadata["description"] = quote(description, safe="._- ")
        if extra_metadata:
            metadata.update({k: quote(str(v), safe="._- ") for k, v in extra_metadata.items()})

        result = self.client.put_object(
            bucket_name=self.bucket,
            object_name=object_name,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
            metadata=metadata,
        )

        record = {
            "bucket": self.bucket,
            "object_key": object_name,
            "version_id": result.version_id,
            "etag": result.etag,
            "sha256": sha256,
            "size_bytes": len(data),
            "original_filename": original_filename,
            "version_tag": version_tag,
            "description": description,
            "uploaded_at": uploaded_at,
        }

        # Store a JSON manifest copy under raw/manifests/ for human-friendly auditability
        manifest_suffix = (result.version_id or sha256[:12]).replace("/", "_")
        safe_name = Path(object_name).stem
        manifest_key = f"raw/manifests/{safe_name}_{manifest_suffix}.json"
        manifest_bytes = json.dumps(record, indent=2).encode("utf-8")
        self.client.put_object(
            bucket_name=self.bucket,
            object_name=manifest_key,
            data=io.BytesIO(manifest_bytes),
            length=len(manifest_bytes),
            content_type="application/json",
        )
        record["manifest_key"] = manifest_key
        return record

    def list_versions(self, object_name: str = RAW_DATA_OBJECT) -> list[dict[str, Any]]:
        """List every MinIO object version for the given object key (newest first)."""
        self.ensure_bucket_with_versioning()
        objects = self.client.list_objects(
            self.bucket,
            prefix=object_name,
            recursive=True,
            include_version=True,
        )

        versions: list[dict[str, Any]] = []
        for obj in objects:
            if obj.object_name != object_name or getattr(obj, "is_delete_marker", False):
                continue

            user_meta: dict[str, str] = {}
            try:
                stat = self.client.stat_object(
                    self.bucket, object_name, version_id=obj.version_id
                )
                for key, val in (stat.metadata or {}).items():
                    lower = key.lower()
                    if lower.startswith("x-amz-meta-"):
                        user_meta[lower.removeprefix("x-amz-meta-")] = unquote(val)
            except S3Error:
                pass

            versions.append({
                "bucket": self.bucket,
                "object_key": obj.object_name,
                "version_id": obj.version_id,
                "is_latest": bool(obj.is_latest),
                "size_bytes": obj.size,
                "etag": obj.etag,
                "last_modified": obj.last_modified.isoformat() if obj.last_modified else None,
                "sha256": user_meta.get("sha256"),
                "version_tag": user_meta.get("version_tag"),
                "description": user_meta.get("description"),
                "original_filename": user_meta.get("original_filename"),
                "row_count": int(user_meta["row_count"]) if "row_count" in user_meta else None,
            })

        versions.sort(key=lambda item: item["last_modified"] or "", reverse=True)
        return versions

    def object_exists(self, object_name: str, version_id: str | None = None) -> bool:
        """Return True if the object (and optional version_id) exists in MinIO."""
        try:
            self.client.stat_object(self.bucket, object_name, version_id=version_id)
            return True
        except S3Error:
            return False

    def download_version(
        self,
        object_name: str,
        destination: Path,
        version_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Download a specific version (or latest if version_id is None) from MinIO
        to a local path. Returns resolved version_id, size_bytes, and sha256.
        """
        self.ensure_bucket_with_versioning()
        stat = self.client.stat_object(self.bucket, object_name, version_id=version_id)
        resolved_version = stat.version_id

        destination.parent.mkdir(parents=True, exist_ok=True)
        response = self.client.get_object(
            self.bucket, object_name, version_id=resolved_version
        )
        try:
            content = response.read()
        finally:
            response.close()
            response.release_conn()

        destination.write_bytes(content)
        return {
            "bucket": self.bucket,
            "object_key": object_name,
            "version_id": resolved_version,
            "size_bytes": len(content),
            "sha256": compute_sha256(content),
            "destination": str(destination),
        }

    def upload_file(
        self,
        local_path: Path,
        object_name: str,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Upload a local processed artifact (e.g., Parquet) into MinIO."""
        self.ensure_bucket_with_versioning()
        data = local_path.read_bytes()
        meta = {"sha256": compute_sha256(data)}
        if metadata:
            meta.update({k: str(v) for k, v in metadata.items()})
        result = self.client.put_object(
            bucket_name=self.bucket,
            object_name=object_name,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
            metadata=meta,
        )
        return {
            "bucket": self.bucket,
            "object_key": object_name,
            "version_id": result.version_id,
            "size_bytes": len(data),
        }
