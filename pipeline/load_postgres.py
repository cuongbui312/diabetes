"""
Load the cleaned diabetes star schema into PostgreSQL and manage ETL run audit logs.

Reuses the exact dimension / fact / bridge builders from `pipeline/05_load_star.py`
so PostgreSQL and DuckDB always contain identical star-schema tables.

Uses PostgreSQL COPY FROM STDIN for fast bulk loading (~100k encounters in a few seconds).

Reads : data/cleaned/encounters_clean.parquet, pipeline/sql/star_schema_pg.sql
Writes: PostgreSQL tables (dim_*, fact_encounter, bridge_*, etl_run)
Run   : python pipeline/load_postgres.py
"""
from __future__ import annotations

import importlib.util
import io
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg
from psycopg.rows import dict_row

from common import CLEAN_FILE

SQL_DIR = Path(__file__).resolve().parent / "sql"
PG_DDL_FILE = SQL_DIR / "star_schema_pg.sql"


def get_database_url() -> str:
    return os.getenv(
        "DATABASE_URL",
        "postgresql://diabetes:diabetes@localhost:5432/diabetes_dw",
    )


def _load_star_builders():
    """Import build_dimensions, build_fact, build_bridges from 05_load_star.py."""
    script_path = Path(__file__).resolve().parent / "05_load_star.py"
    spec = importlib.util.spec_from_file_location("step05_load_star", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ensure_etl_run_table(conn: psycopg.Connection) -> None:
    """Create the etl_run audit table if it does not exist yet."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS etl_run (
            run_id               VARCHAR(64) PRIMARY KEY,
            trigger_source       VARCHAR(32) NOT NULL,
            minio_bucket         VARCHAR(128) NOT NULL,
            data_object_key      VARCHAR(256) NOT NULL,
            data_version_id      VARCHAR(128),
            mapping_object_key   VARCHAR(256),
            mapping_version_id   VARCHAR(128),
            status               VARCHAR(24) NOT NULL,
            rows_raw             INTEGER,
            rows_cleaned         INTEGER,
            readmit_30_rate      DOUBLE PRECISION,
            duckdb_synced        BOOLEAN NOT NULL DEFAULT FALSE,
            analysis_ran         BOOLEAN NOT NULL DEFAULT FALSE,
            started_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            finished_at          TIMESTAMPTZ,
            error_message        TEXT
        );
        """
    )


class PostgresWarehouse:
    """PostgreSQL star-schema loader and ETL audit store."""

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or get_database_url()

    def connect(self) -> psycopg.Connection:
        return psycopg.connect(self.database_url, row_factory=dict_row)

    def ensure_audit_table(self) -> None:
        with self.connect() as conn:
            _ensure_etl_run_table(conn)
            conn.commit()

    def check_health(self) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute("SELECT current_database() AS db, version() AS version").fetchone()
            has_fact = conn.execute(
                "SELECT to_regclass('public.fact_encounter') IS NOT NULL AS exists"
            ).fetchone()
            fact_rows = None
            if has_fact and has_fact["exists"]:
                count_row = conn.execute("SELECT COUNT(*) AS n FROM fact_encounter").fetchone()
                fact_rows = int(count_row["n"]) if count_row else 0
        return {
            "database": row["db"] if row else None,
            "connected": True,
            "fact_encounter_rows": fact_rows,
        }

    def create_etl_run(
        self,
        run_id: str,
        trigger_source: str,
        minio_bucket: str,
        data_object_key: str,
        data_version_id: str | None = None,
        mapping_object_key: str | None = None,
        mapping_version_id: str | None = None,
        status: str = "PENDING",
    ) -> dict[str, Any]:
        with self.connect() as conn:
            _ensure_etl_run_table(conn)
            row = conn.execute(
                """
                INSERT INTO etl_run (
                    run_id, trigger_source, minio_bucket, data_object_key,
                    data_version_id, mapping_object_key, mapping_version_id, status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    run_id,
                    trigger_source,
                    minio_bucket,
                    data_object_key,
                    data_version_id,
                    mapping_object_key,
                    mapping_version_id,
                    status,
                ),
            ).fetchone()
            conn.commit()
        return _serialize_run(row)

    def update_etl_run(self, run_id: str, **fields: Any) -> dict[str, Any] | None:
        allowed = {
            "data_version_id",
            "mapping_object_key",
            "mapping_version_id",
            "status",
            "rows_raw",
            "rows_cleaned",
            "readmit_30_rate",
            "duckdb_synced",
            "analysis_ran",
            "finished_at",
            "error_message",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_etl_run(run_id)

        assignments = ", ".join(f"{col} = %s" for col in updates)
        values = list(updates.values()) + [run_id]
        with self.connect() as conn:
            _ensure_etl_run_table(conn)
            row = conn.execute(
                f"UPDATE etl_run SET {assignments} WHERE run_id = %s RETURNING *",
                values,
            ).fetchone()
            conn.commit()
        return _serialize_run(row) if row else None

    def get_etl_run(self, run_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            _ensure_etl_run_table(conn)
            row = conn.execute("SELECT * FROM etl_run WHERE run_id = %s", (run_id,)).fetchone()
        return _serialize_run(row) if row else None

    def list_etl_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.connect() as conn:
            _ensure_etl_run_table(conn)
            rows = conn.execute(
                "SELECT * FROM etl_run ORDER BY started_at DESC LIMIT %s",
                (limit,),
            ).fetchall()
        return [_serialize_run(r) for r in rows]

    def load_star_schema(self, clean_df: pd.DataFrame | None = None) -> dict[str, Any]:
        """Build star-schema tables from cleaned DataFrame and bulk-load into PostgreSQL."""
        df = clean_df if clean_df is not None else pd.read_parquet(CLEAN_FILE)
        star = _load_star_builders()

        dims = star.build_dimensions(df)
        fact = star.build_fact(df, dims)
        bridges = star.build_bridges(df, dims)
        tables = {**dims, "fact_encounter": fact, **bridges}

        ddl = PG_DDL_FILE.read_text(encoding="utf-8")
        row_counts: dict[str, int] = {}

        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(ddl)
                for table_name, table_df in tables.items():
                    columns = ", ".join(table_df.columns)
                    buffer = io.StringIO()
                    table_df.to_csv(buffer, index=False, header=False, na_rep="\\N")
                    buffer.seek(0)
                    copy_sql = (
                        f"COPY {table_name} ({columns}) "
                        "FROM STDIN WITH (FORMAT CSV, NULL '\\N')"
                    )
                    with cur.copy(copy_sql) as copy:
                        copy.write(buffer.getvalue())
                    row_counts[table_name] = len(table_df)
                    print(f"  [postgres] {table_name:<30} {len(table_df):>8,} rows")

                check = cur.execute(
                    "SELECT COUNT(*) AS n, AVG(readmit_30)::DOUBLE PRECISION AS rate "
                    "FROM fact_encounter"
                ).fetchone()
            conn.commit()

        rate_db = float(check["rate"]) if check and check["rate"] is not None else 0.0
        n_db = int(check["n"]) if check else 0
        expected_rate = float(df["readmit_30"].mean())
        assert n_db == len(df), f"Row count mismatch in PostgreSQL: {n_db} != {len(df)}"
        assert abs(rate_db - expected_rate) < 1e-10, (
            f"Readmission rate mismatch in PostgreSQL: {rate_db} != {expected_rate}"
        )

        return {
            "tables": row_counts,
            "fact_rows": n_db,
            "readmit_30_rate": rate_db,
        }

    def get_warehouse_summary(self) -> dict[str, Any]:
        """Query PostgreSQL star schema for quick OLAP verification in Swagger."""
        with self.connect() as conn:
            has_fact = conn.execute(
                "SELECT to_regclass('public.fact_encounter') IS NOT NULL AS exists"
            ).fetchone()
            if not has_fact or not has_fact["exists"]:
                return {
                    "loaded": False,
                    "message": "Star schema not loaded yet. Trigger POST /api/v1/etl/trigger first.",
                }

            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_encounters,
                    COUNT(DISTINCT p.patient_nbr) AS unique_patients,
                    SUM(f.readmit_30) AS readmit_30_count,
                    ROUND((100.0 * AVG(f.readmit_30))::NUMERIC, 2) AS readmit_30_pct
                FROM fact_encounter f
                JOIN dim_patient p USING (patient_key)
                """
            ).fetchone()

            by_prior = conn.execute(
                """
                SELECT
                    CASE
                        WHEN number_inpatient = 0 THEN '0'
                        WHEN number_inpatient = 1 THEN '1'
                        WHEN number_inpatient = 2 THEN '2'
                        ELSE '>=3'
                    END AS prior_admissions,
                    COUNT(*) AS encounters,
                    SUM(readmit_30) AS readmit_30_count,
                    ROUND((100.0 * AVG(readmit_30))::NUMERIC, 2) AS readmit_30_pct
                FROM fact_encounter
                GROUP BY 1
                ORDER BY MIN(number_inpatient)
                """
            ).fetchall()

            by_discharge = conn.execute(
                """
                SELECT
                    d.discharge_group,
                    COUNT(*) AS encounters,
                    ROUND((100.0 * AVG(f.readmit_30))::NUMERIC, 2) AS readmit_30_pct
                FROM fact_encounter f
                JOIN dim_discharge d USING (discharge_key)
                GROUP BY d.discharge_group
                ORDER BY readmit_30_pct DESC
                """
            ).fetchall()

        return {
            "loaded": True,
            "total_encounters": int(totals["total_encounters"]),
            "unique_patients": int(totals["unique_patients"]),
            "readmit_30_count": int(totals["readmit_30_count"]),
            "readmit_30_pct": float(totals["readmit_30_pct"]),
            "by_prior_admissions": [
                {
                    "prior_admissions": r["prior_admissions"],
                    "encounters": int(r["encounters"]),
                    "readmit_30_count": int(r["readmit_30_count"]),
                    "readmit_30_pct": float(r["readmit_30_pct"]),
                }
                for r in by_prior
            ],
            "by_discharge_group": [
                {
                    "discharge_group": r["discharge_group"],
                    "encounters": int(r["encounters"]),
                    "readmit_30_pct": float(r["readmit_30_pct"]),
                }
                for r in by_discharge
            ],
        }


def _serialize_run(row: dict[str, Any] | None) -> dict[str, Any]:
    if row is None:
        return {}
    out = dict(row)
    for dt_col in ("started_at", "finished_at"):
        val = out.get(dt_col)
        if isinstance(val, datetime):
            out[dt_col] = val.astimezone(timezone.utc).isoformat()
    return out


def main() -> None:
    wh = PostgresWarehouse()
    result = wh.load_star_schema()
    print(
        f"Loaded PostgreSQL warehouse: {result['fact_rows']:,} encounters, "
        f"readmit_30 rate = {result['readmit_30_rate']:.2%}"
    )


if __name__ == "__main__":
    main()
