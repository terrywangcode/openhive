"""Minimal HTTP entrypoint for gateway containers used in K8s baseline tests."""

from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="OpenHive Gateway Baseline", redirect_slashes=False)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {
        "status": "ok",
        "role": "gateway",
    }
