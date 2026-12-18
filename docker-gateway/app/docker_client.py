import docker

from fastapi import HTTPException


try:
    client = docker.DockerClient(
        base_url="unix:///var/run/docker.sock"
    ) 

    client.ping()

except Exception as exc:
    raise RuntimeError(
        f"Unable to connect to Docker Engine: {exc}"
    )
