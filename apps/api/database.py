"""SQLite session configuration with a local-only default."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import inspect, text
from sqlmodel import Session, SQLModel, create_engine

from apps.api.runtime import default_database_url

DATABASE_URL = os.getenv("EVOLENS_DATABASE_URL", default_database_url())
if DATABASE_URL.startswith("sqlite:///"):
    configured_path = Path(DATABASE_URL.removeprefix("sqlite:///"))
    if not configured_path.is_absolute():
        configured_path = Path.cwd() / configured_path
    configured_path.parent.mkdir(parents=True, exist_ok=True)
CONNECT_ARGS = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=CONNECT_ARGS)


_V3_COLUMNS: dict[str, dict[str, str]] = {
    "lab_projects_v2": {
        "archived": "BOOLEAN NOT NULL DEFAULT 0",
        "deleted_at": "DATETIME",
    },
    "channel_experiments_v2": {
        "dataset_version_id": "VARCHAR",
        "preprocessing_version_id": "VARCHAR",
        "split_version_id": "VARCHAR",
        "response_curve_json": "VARCHAR",
        "transformed_input_checksum": "VARCHAR",
        "relationship_status": "VARCHAR NOT NULL DEFAULT 'legacy_unlinked'",
        "assessment_json": "VARCHAR",
    },
    "model_experiments_v2": {
        "dataset_version_id": "VARCHAR",
        "preprocessing_version_id": "VARCHAR",
        "split_version_id": "VARCHAR",
        "input_mode": "VARCHAR NOT NULL DEFAULT 'legacy_unlinked'",
        "sensor_design_id": "VARCHAR",
        "response_curve_json": "VARCHAR",
        "transformed_input_checksum": "VARCHAR",
        "relationship_status": "VARCHAR NOT NULL DEFAULT 'legacy_unlinked'",
        "seed_json": "VARCHAR NOT NULL DEFAULT '{}'",
        "reference_model_id": "VARCHAR",
    },
    "verification_reports_v2": {
        "dataset_version_id": "VARCHAR",
        "preprocessing_version_id": "VARCHAR",
        "split_version_id": "VARCHAR",
        "sensor_design_id": "VARCHAR",
        "input_mode": "VARCHAR NOT NULL DEFAULT 'legacy_unlinked'",
        "relationship_status": "VARCHAR NOT NULL DEFAULT 'legacy_unlinked'",
        "assessment_json": "VARCHAR",
    },
    "inference_runs_v2": {
        "dataset_version_id": "VARCHAR",
        "preprocessing_version_id": "VARCHAR",
        "split_version_id": "VARCHAR",
        "sensor_design_id": "VARCHAR",
        "input_mode": "VARCHAR NOT NULL DEFAULT 'legacy_unlinked'",
        "relationship_status": "VARCHAR NOT NULL DEFAULT 'legacy_unlinked'",
        "compatibility_json": "VARCHAR",
        "prediction_checksum": "VARCHAR",
    },
}


def _apply_additive_migrations() -> None:
    """Add provenance fields without inventing links for inherited records."""

    if not DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as connection:
        tables = set(inspect(connection).get_table_names())
        for table, additions in _V3_COLUMNS.items():
            if table not in tables:
                continue
            existing = {item["name"] for item in inspect(connection).get_columns(table)}
            for column, definition in additions.items():
                if column not in existing:
                    connection.execute(
                        text(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {definition}')
                    )
        if "jobs_v3" in tables:
            connection.execute(
                text(
                    "UPDATE jobs_v3 SET status='failed', stage='interrupted', "
                    "recovery_status='retry_required', "
                    'error_json=\'{"message":"API restarted before the job completed"}\', '
                    "updated_at=CURRENT_TIMESTAMP WHERE status IN ('running','cancelling')"
                )
            )
        if "schema_migrations" in tables:
            connection.execute(
                text(
                    "INSERT OR IGNORE INTO schema_migrations "
                    "(version, description, applied_at) VALUES "
                    "('project-evidence-v3', "
                    "'Add immutable project evidence provenance; inherited links remain "
                    "legacy_unlinked', "
                    "CURRENT_TIMESTAMP)"
                )
            )
        if "lab_projects_v2" in tables:
            connection.execute(
                text(
                    "UPDATE lab_projects_v2 SET name='HYPSO Reference Experiment', "
                    "updated_at=CURRENT_TIMESTAMP "
                    "WHERE name LIKE 'HYPSO %' AND ("
                    "objective LIKE 'Design and verify a compact virtual sensor for "
                    "sea, land, and cloud classification%' OR "
                    "objective LIKE 'Validate a compact sea, land, and cloud candidate "
                    "virtual sensor%')"
                )
            )
        if "schema_migrations" in tables:
            connection.execute(
                text(
                    "INSERT OR IGNORE INTO schema_migrations "
                    "(version, description, applied_at) VALUES "
                    "('reference-experiment-language-v5', "
                    "'Use durable reference-experiment language for inherited projects', "
                    "CURRENT_TIMESTAMP)"
                )
            )
        if "schema_migrations" in tables:
            connection.execute(
                text(
                    "INSERT OR IGNORE INTO schema_migrations "
                    "(version, description, applied_at) VALUES "
                    "('consumer-language-v4', "
                    "'Rename the inherited HYPSO reference project without changing evidence', "
                    "CURRENT_TIMESTAMP)"
                )
            )


def initialize_database() -> None:
    SQLModel.metadata.create_all(engine)
    _apply_additive_migrations()


def session_dependency() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
