
import httpx

from fastapi import HTTPException

from app.core.config import settings


class DockerGatewayService:

    def __init__(self):
        self.base_url = settings.DOCKER_GATEWAY_URL.rstrip("/")
        self.timeout = settings.REQUEST_TIMEOUT

    async def get_container_stats(self, container_id: str):
        url = f"{self.base_url}/containers/{container_id}/stats"

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout
            ) as client:

                response = await client.get(url)

                if response.status_code == 404:
                    raise HTTPException(
                        status_code=404,
                        detail="Container not found"
                    )

                if response.status_code == 409:
                    raise HTTPException(
                        status_code=409,
                        detail="Container is not running"
                    )

                response.raise_for_status()

                return response.json()

        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504,
                detail="Docker Gateway request timed out"
            )

        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Docker Gateway connection error: {exc}"
            )


docker_gateway_service = DockerGatewayService()
