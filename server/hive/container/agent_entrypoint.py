"""Minimal HTTP entrypoint for agent-runtime containers.

This keeps the container image deployable before ContainerAgentPool lands.
It provides readiness/liveness probes plus explicit workspace metadata.
"""

from __future__ import annotations

import os

from fastapi import FastAPI

app = FastAPI(title="OpenHive Agent Runtime", redirect_slashes=False)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {
        "status": "ok",
        "role": "agent",
        "workspace": os.getenv("HIVE_WORKSPACE", ""),
    }
