import json
import uuid

from datetime import datetime, timezone

from app.core.config import settings
from app.database.connection import database_connection
from app.services.prometheus_service import (
    prometheus_service
)


PROMETHEUS_CONNECTION_ID = "prometheus-local"


def utc_now():

    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


async def refresh_telemetry_catalog():

    series = await prometheus_service.discover_series()

    metadata = await (
        prometheus_service.get_metric_metadata()
    )

    discovered_metrics = {}

    for item in series:

        metric_name = item.get("__name__")

        if not metric_name:
            continue

        labels = discovered_metrics.setdefault(
            metric_name, set()
        )

        labels.update(
            label
            for label in item
            if label != "__name__"
        )

    now = utc_now()

    with database_connection() as conn:

        conn.execute(
            """
            INSERT INTO connections (
                id,
                name,
                connection_type,
                endpoint,
                status,
                last_checked_at,
                updated_at
            )
            VALUES (
                ?, ?, 'prometheus', ?,
                'connected', ?, ?
            )

            ON CONFLICT(id) DO UPDATE SET
                endpoint = excluded.endpoint,
                status = 'connected',
                last_checked_at = excluded.last_checked_at,
                updated_at = excluded.updated_at
            """,
            (
                PROMETHEUS_CONNECTION_ID,
                "Local Prometheus",
                settings.PROMETHEUS_URL,
                now,
                now
            )
        )

        for metric_name, labels in discovered_metrics.items():

            entries = metadata.get(metric_name, [])

            metric_types = {
                entry.get("type")
                for entry in entries
                if entry.get("type")
            }

            help_texts = {
                entry.get("help")
                for entry in entries
                if entry.get("help")
            }

            metric_type = (
                next(iter(metric_types))
                if len(metric_types) == 1
                else None
            )

            help_text = (
                next(iter(help_texts))
                if len(help_texts) == 1
                else None
            )

            conn.execute(
                """
                INSERT INTO telemetry_catalog (
                    id,
                    connection_id,
                    metric_name,
                    metric_type,
                    help_text,
                    labels_json,
                    discovered_at,
                    last_seen_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(
                    connection_id, metric_name
                ) DO UPDATE SET
                    metric_type = excluded.metric_type,
                    help_text = excluded.help_text,
                    labels_json = excluded.labels_json,
                    last_seen_at = excluded.last_seen_at
                """,
                (
                    str(uuid.uuid4()),
                    PROMETHEUS_CONNECTION_ID,
                    metric_name,
                    metric_type,
                    help_text,
                    json.dumps(sorted(labels)),
                    now,
                    now
                )
            )

    return {
        "connection_id": PROMETHEUS_CONNECTION_ID,
        "discovered_count": len(discovered_metrics),
        "refreshed_at": now
    }


def list_catalog_metrics(metric_prefix: str = ""):

    with database_connection() as conn:

        rows = conn.execute(
            """
            SELECT *
            FROM telemetry_catalog
            WHERE connection_id = ?
            ORDER BY metric_name
            """,
            (PROMETHEUS_CONNECTION_ID,)
        ).fetchall()

    metrics = []

    for row in rows:

        metric = dict(row)

        if not metric["metric_name"].startswith(
            metric_prefix
        ):
            continue

        metric["labels"] = json.loads(
            metric.pop("labels_json")
        )

        metrics.append(metric)

    return metrics