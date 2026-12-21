
import httpx
import json
import time

from fastapi import HTTPException

from app.core.config import settings


class PrometheusService:

    def __init__(self):
        self.base_url = settings.PROMETHEUS_URL.rstrip("/")
        self.timeout = settings.REQUEST_TIMEOUT

    async def query(self, promql: str):
        """
        Execute an instant Prometheus query.
        """

        url = f"{self.base_url}/api/v1/query"

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout
            ) as client:

                response = await client.get(
                    url,
                    params={"query": promql}
                )

                response.raise_for_status()
                result = response.json()

                if result.get("status") != "success":
                    raise HTTPException(
                        status_code=502,
                        detail="Prometheus query failed"
                    )

                return result["data"]

        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504,
                detail="Prometheus request timed out"
            )

        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Prometheus connection error: {exc}"
            )

    async def query_range(
        self,
        promql: str,
        start: str,
        end: str,
        step: str = "15s"
    ):
        """
        Execute a Prometheus range query.
        """

        url = f"{self.base_url}/api/v1/query_range"

        params = {
            "query": promql,
            "start": start,
            "end": end,
            "step": step
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout
            ) as client:

                response = await client.get(
                    url,
                    params=params
                )

                response.raise_for_status()
                result = response.json()

                if result.get("status") != "success":
                    raise HTTPException(
                        status_code=502,
                        detail="Prometheus range query failed"
                    )

                return result["data"]

        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504,
                detail="Prometheus request timed out"
            )

        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Prometheus connection error: {exc}"
            )

    async def get_alerts(self):
        """
        Retrieve active alerts directly from Prometheus.

        This endpoint provides activeAt, which identifies
        when an alert entered its current active episode.
        """

        url = f"{self.base_url}/api/v1/alerts"

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout
            ) as client:

                response = await client.get(url)
                response.raise_for_status()

                result = response.json()

                if result.get("status") != "success":
                    raise HTTPException(
                        status_code=502,
                        detail="Prometheus alerts request failed"
                    )

                return result["data"].get("alerts", [])

        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504,
                detail="Prometheus request timed out"
            )

        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Prometheus connection error: {exc}"
            )

    async def _get_discovery_data(
        self,
        path: str,
        params=None
    ):

        url = f"{self.base_url}/api/v1/{path}"

        try:

            async with httpx.AsyncClient(
                timeout=self.timeout
            ) as client:

                response = await client.get(
                    url,
                    params=params
                )

                response.raise_for_status()

                result = response.json()

                if result.get("status") != "success":

                    raise HTTPException(
                        status_code=502,
                        detail="Prometheus discovery failed"
                    )

                return result["data"]

        except httpx.TimeoutException:

            raise HTTPException(
                status_code=504,
                detail="Prometheus request timed out"
            )

        except (httpx.HTTPError, ValueError, KeyError):

            raise HTTPException(
                status_code=502,
                detail="Prometheus discovery request failed"
            )


    async def list_metrics(self):

        now = time.time()

        return await self._get_discovery_data(
            "label/__name__/values",
            params={
                "start": now - 3600,
                "end": now
            }
        )


    async def get_metric_metadata(
        self,
        metric_name: str | None = None
    ):

        params = {}

        if metric_name is not None:
            params["metric"] = metric_name

        return await self._get_discovery_data(
            "metadata",
            params=params
        )


    async def get_metric_labels(
        self,
        metric_name: str
    ):

        now = time.time()

        selector = (
            "{__name__="
            + json.dumps(metric_name)
            + "}"
        )

        labels = await self._get_discovery_data(
            "labels",
            params={
                "match[]": selector,
                "start": now - 3600,
                "end": now
            }
        )

        return [
            label
            for label in labels
            if label != "__name__"
        ]


    async def discover_series(self):

        now = time.time()

        series = await self._get_discovery_data(
            "series",
            params={
                "match[]": '{__name__=~".+"}',
                "start": now - 3600,
                "end": now,
                "limit": 5001
            }
        )

        if len(series) > 5000:

            raise HTTPException(
                status_code=422,
                detail="Telemetry discovery series limit exceeded"
            )

        return series
prometheus_service = PrometheusService()
