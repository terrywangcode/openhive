"""Minimal HTTP entrypoint for sandbox containers."""

from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="OpenHive Sandbox", redirect_slashes=False)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {
        "status": "ok",
        "role": "sandbox",
    }
