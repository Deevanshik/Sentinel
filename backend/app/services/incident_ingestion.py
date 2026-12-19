
import asyncio
import hashlib
import json
import logging

import httpx

from app.core.config import settings
from app.services.incident_service import ingest_signal
from app.services.prometheus_service import prometheus_service


logger = logging.getLogger(__name__)


class IncidentIngestionService:

    def __init__(self):

        self.docker_gateway_url = (
            settings.DOCKER_GATEWAY_URL.rstrip("/")
        )

        self.poll_interval = 5

        self.running = False

    async def poll_docker_events(self):

        """
        Retrieve recent Docker events and convert
        abnormal container events into incidents.
        """

        url = f"{self.docker_gateway_url}/events"

        async with httpx.AsyncClient(timeout=20) as client:

            response = await client.get(
                url,
                params={
                    "since_seconds": 15,
                    "limit": 500
                }
            )

            response.raise_for_status()

            events = response.json().get("events", [])

        for event in events:

            action = event.get("action")

            actor = event.get("actor", {})

            container_id = actor.get("ID")

            attributes = actor.get("Attributes", {})

            container_name = attributes.get(
                "name",
                "unknown"
            )

            if not container_id:
                continue

            # Only abnormal events become incidents.

            if action == "oom":

                problem = "container_oom"

                severity = "critical"

                title = f"Container OOM: {container_name}"

                description = (
                    f"Container {container_name} "
                    "experienced an out-of-memory event."
                )

            elif action == "die":

                exit_code = attributes.get(
                    "exitCode",
                    "unknown"
                )

                # A clean exit is not automatically an incident.
                if str(exit_code) == "0":
                    continue

                problem = "container_crashed"

                severity = "critical"

                title = f"Container crashed: {container_name}"

                description = (
                    f"Container {container_name} "
                    f"exited with code {exit_code}."
                )

            elif action == "health_status: unhealthy":

                problem = "container_unhealthy"

                severity = "warning"

                title = f"Container unhealthy: {container_name}"

                description = (
                    f"Container {container_name} "
                    "reported an unhealthy state."
                )

            else:
                continue

            # Docker provides timeNano as a unique event timestamp.
            # Include action and container identity as well.

            event_identity = {
                "time_nano": event.get("time_nano"),
                "action": action,
                "container_id": container_id
            }

            source_event_id = hashlib.sha256(
                json.dumps(
                    event_identity,
                    sort_keys=True
                ).encode("utf-8")
            ).hexdigest()

            identity = {
                "container_id": container_id,
                "problem": problem
            }

            metadata = {
                "container_id": container_id,
                "container_name": container_name,
                "docker_action": action,
                "attributes": attributes,
                "docker_event_time": event.get("time")
            }

            result = ingest_signal(
                source="docker",
                source_event_id=source_event_id,
                identity=identity,
                title=title,
                description=description,
                severity=severity,
                metadata=metadata
            )

            if result["event_inserted"]:

                logger.info(
                    "Docker incident ingested: %s",
                    result["incident_id"]
                )

    async def poll_prometheus_alerts(self):

        """
        Retrieve currently firing Prometheus alerts.

        Alertmanager is not required.
        """

        result = await prometheus_service.query(
            'ALERTS{alertstate="firing"}'
        )

        alerts = result.get("result", [])

        for alert in alerts:

            labels = alert.get("metric", {})

            alert_name = labels.get(
                "alertname",
                "unknown_alert"
            )

            severity = labels.get(
                "severity",
                "warning"
            )

            # All stable labels identify the alert.
            # Exclude alertstate because it is a state,
            # not part of the alert's identity.

            identity_labels = {
                key: value
                for key, value in labels.items()
                if key != "alertstate"
            }

            identity = {
                "alert": alert_name,
                "labels": identity_labels
            }

            fingerprint = hashlib.sha256(
                json.dumps(
                    identity,
                    sort_keys=True
                ).encode("utf-8")
            ).hexdigest()

            source_event_id = (
                f"prometheus:{fingerprint}:firing"
            )

            metadata = {
                "alert_name": alert_name,
                "labels": labels,
                "value": alert.get("value")
            }

            ingest_signal(
                source="prometheus",
                source_event_id=source_event_id,
                identity=identity,
                title=f"Prometheus alert: {alert_name}",
                description=(
                    f"Prometheus reports that "
                    f"{alert_name} is firing."
                ),
                severity=severity,
                metadata=metadata
            )

    async def poll_once(self):

        """
        Perform one complete ingestion cycle.
        """

        try:

            await self.poll_docker_events()

        except Exception:

            logger.exception(
                "Docker event ingestion failed"
            )

        try:

            await self.poll_prometheus_alerts()

        except Exception:

            logger.exception(
                "Prometheus alert ingestion failed"
            )

    async def run(self):

        """
        Continuously poll monitoring sources.
        """

        self.running = True

        logger.info(
            "Incident ingestion service started"
        )

        while self.running:

            await self.poll_once()

            await asyncio.sleep(
                self.poll_interval
            )

    def stop(self):

        self.running = False


incident_ingestion_service = IncidentIngestionService()
