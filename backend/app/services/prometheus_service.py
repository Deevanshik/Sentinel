
import httpx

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

prometheus_service = PrometheusService()
