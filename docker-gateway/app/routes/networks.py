
from fastapi import APIRouter

from app.docker_client import client

router = APIRouter(prefix="/networks", tags=["Networks"])


@router.get("")
def list_networks():
    networks = client.networks.list()

    return [
        {
            "id": network.id,
            "name": network.name,
            "driver": network.attrs.get("Driver"),
            "scope": network.attrs.get("Scope"),
            "containers": list(
                (network.attrs.get("Containers") or {}).keys()
            )
        }
        for network in networks
    ]
