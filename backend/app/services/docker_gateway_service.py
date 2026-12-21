
import httpx

from fastapi import HTTPException

from app.core.config import settings


class DockerGatewayService:

    def __init__(self):
        self.base_url = settings.DOCKER_GATEWAY_URL.rstrip("/")
        self.timeout = settings.REQUEST_TIMEOUT

    async def _get(self, path: str):
        url = f"{self.base_url}{path}"

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout
            ) as client:

                response = await client.get(url)
                response.raise_for_status()

                return response.json()

        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504,
                detail="Docker Gateway request timed out"
            )

        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code

            if status_code == 404:
                raise HTTPException(
                    status_code=404,
                    detail="Docker resource not found"
                )

            if status_code == 409:
                raise HTTPException(
                    status_code=409,
                    detail="Container is not running"
                )

            raise HTTPException(
                status_code=502,
                detail=f"Docker Gateway returned HTTP {status_code}"
            )

        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Docker Gateway connection error: {exc}"
            )

    async def get_containers(self):
        return await self._get("/containers?all=true")

    async def get_container_config(self, container_id: str):
        return await self._get(
            f"/containers/{container_id}/config"
        )

    async def get_container_stats(self, container_id: str):
        return await self._get(
            f"/containers/{container_id}/stats"
        )

    
    async def get_container_details(self, container_id: str):
        return await self._get(f"/containers/{container_id}")

    async def get_container_logs(
        self,
        container_id: str,
        tail: int = 100
    ):
        return await self._get(
            f"/containers/{container_id}/logs?tail={tail}"
        )


docker_gateway_service = DockerGatewayService()
