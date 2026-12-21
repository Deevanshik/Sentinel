
import httpx
import json
import time
import asyncio
import json

from fastapi import HTTPException

from app.core.config import settings

from app.services.promql_validator import (
    validate_promql,
    validate_range_query
)


class PrometheusService:

    def __init__(self):
        self.base_url = settings.PROMETHEUS_URL.rstrip("/")
        self.timeout = settings.REQUEST_TIMEOUT
        self.query_semaphore = asyncio.Semaphore(
            settings.PROMQL_MAX_CONCURRENT_QUERIES
        )

    async def query(self, promql: str):

        promql = validate_promql(promql)

        return await self._execute_query(
            endpoint="query",
            params={
                "query": promql
            }
        )
  
    async def query_range(
        self,
        promql: str,
        start: str,
        end: str,
        step: str = "15s"
    ):

        params = validate_range_query(
            promql=promql,
            start=start,
            end=end,
            step=step
        )

        return await self._execute_query(
            endpoint="query_range",
            params=params
        )
 
    async def _execute_query(
        self,
        endpoint: str,
        params: dict
    ):

        url = f"{self.base_url}/api/v1/{endpoint}"

        params = {
            **params,
            "timeout": f"{settings.PROMQL_TIMEOUT_SECONDS}s",
            "limit": settings.PROMQL_MAX_SERIES + 1
        }

        try:

            async with asyncio.timeout(
                settings.PROMQL_TIMEOUT_SECONDS
            ):

                async with self.query_semaphore:

                    async with httpx.AsyncClient(
                        timeout=settings.PROMQL_TIMEOUT_SECONDS
                    ) as client:

                        async with client.stream(
                            "GET",
                            url,
                            params=params
                        ) as response:

                            if response.status_code in (400, 422):

                                raise HTTPException(
                                    status_code=422,
                                    detail="Prometheus rejected the query"
                                )

                            response.raise_for_status()

                            body = bytearray()

                            async for chunk in response.aiter_bytes(
                                chunk_size=65536
                            ):

                                if (
                                    len(body) + len(chunk)
                                    > settings.PROMQL_MAX_RESPONSE_BYTES
                                ):

                                    raise HTTPException(
                                        status_code=413,
                                        detail="Prometheus response exceeds size limit"
                                    )

                                body.extend(chunk)

                        result = json.loads(body)

                        if (
                            not isinstance(result, dict)
                            or result.get("status") != "success"
                        ):

                            raise HTTPException(
                                status_code=502,
                                detail="Prometheus query failed"
                            )

                        data = result.get("data")

                        if (
                            not isinstance(data, dict)
                            or not isinstance(data.get("result"), list)
                            or data.get("resultType") not in (
                                "vector", "matrix", "scalar", "string"
                            )
                        ):

                            raise HTTPException(
                                status_code=502,
                                detail="Invalid Prometheus response"
                            )

                        if data["resultType"] in ("vector", "matrix"):

                            if (
                                len(data["result"])
                                > settings.PROMQL_MAX_SERIES
                            ):

                                raise HTTPException(
                                    status_code=422,
                                    detail="Query exceeds maximum returned series"
                                )

                        if result.get("warnings"):
                            data["warnings"] = result["warnings"]

                        return data

        except (TimeoutError, httpx.TimeoutException):

            raise HTTPException(
                status_code=504,
                detail="Prometheus query timed out"
            )

        except httpx.HTTPError:

            raise HTTPException(
                status_code=502,
                detail="Prometheus connection failed"
            )

        except (json.JSONDecodeError, UnicodeDecodeError):

            raise HTTPException(
                status_code=502,
                detail="Invalid JSON returned by Prometheus"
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
