from fastapi import HTTPException

from app.services.docker_gateway_service import (
    docker_gateway_service
)


async def get_container_context(container_id: str):

    details = await (
        docker_gateway_service.get_container_details(
            container_id
        )
    )

    live_metrics = {
        "available": False,
        "source": "docker-gateway",
        "reason": None,
        "data": None
    }

    if details["status"] != "running":

        live_metrics["reason"] = (
            f"Container state is {details['status']}"
        )

    else:

        try:

            stats = await (
                docker_gateway_service.get_container_stats(
                    details["id"]
                )
            )

            live_metrics["available"] = True
            live_metrics["data"] = stats

        except HTTPException as exc:

            if exc.status_code == 409:

                # Container stopped between inspection
                # and stats collection.
                live_metrics["reason"] = (
                    "Container stopped during stats collection"
                )

                details = await (
                    docker_gateway_service.get_container_details(
                        details["id"]
                    )
                )

            else:
                live_metrics["reason"] = exc.detail

    return {
        "details": details,
        "live_metrics": live_metrics
    }