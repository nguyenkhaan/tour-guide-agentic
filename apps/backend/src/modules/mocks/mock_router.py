"""Deterministic HTTP mocks for local tests and fault-injection demos."""

import asyncio
from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry
from src.modules.mocks.mock_booking import mock_booking_gateway

router = APIRouter(prefix="/mock", tags=["local-mocks"], include_in_schema=False)
registry = FixtureDestinationRegistry.default()


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "synthetic": True,
            "error": {"code": code, "message": message},
        },
    )


def supported_destination(destination_id: str) -> bool:
    try:
        registry.get(destination_id)
    except ValueError:
        return False
    return True


class HoldRequest(BaseModel):
    destination_id: str
    option_id: str
    idempotency_key: str | None = None


class ApprovalRequest(BaseModel):
    approval_id: str | None = None


class ConfirmRequest(ApprovalRequest):
    hold_id: str


class CancelRequest(ApprovalRequest):
    booking_id: str


@router.get("/weather/forecast")
async def weather_forecast(
    destination_id: str,
    scenario: Literal["success", "timeout", "rate_limited", "anomalous"] = "success",
    delay_ms: int = Query(default=1000, ge=0, le=10_000),
) -> JSONResponse:
    if not supported_destination(destination_id):
        return error_response(404, "DESTINATION_NOT_FOUND", "Destination is not in the registry")

    if scenario == "timeout":
        await asyncio.sleep(delay_ms / 1000)
        return error_response(504, "UPSTREAM_TIMEOUT", "Synthetic weather dependency timed out")
    if scenario == "rate_limited":
        return error_response(429, "RATE_LIMITED", "Synthetic weather rate limit reached")
    if scenario == "anomalous":
        return JSONResponse(
            status_code=200,
            content={
                "destination_id": destination_id,
                "synthetic": True,
                "data_quality": {"anomalous": True, "reason": "invalid forecast fields"},
                "forecast": {
                    "weather_code": "unknown-storm",
                    "precipitation_mm": -1,
                    "observed_at": None,
                },
            },
        )

    return JSONResponse(
        status_code=200,
        content={
            "destination_id": destination_id,
            "synthetic": True,
            "data_quality": {"anomalous": False},
            "forecast": {
                "weather_code": 1,
                "precipitation_mm": 0.2,
                "observed_at": "2026-10-31T08:00:00+07:00",
            },
        },
    )


@router.get("/booking/search")
async def booking_search(destination_id: str) -> JSONResponse:
    try:
        options = mock_booking_gateway.search_availability(destination_id)
    except Exception:
        return error_response(404, "DESTINATION_NOT_FOUND", "Destination is not in the registry")
    return JSONResponse(
        status_code=200,
        content={
            "destination_id": destination_id,
            "synthetic": True,
            "items": [
                {
                    "option_id": option.option_id,
                    "name": option.name,
                    "price_vnd": option.price_vnd,
                    "cancellation_policy": option.cancellation_policy,
                    "synthetic": True,
                }
                for option in options
            ],
        },
    )


@router.post("/booking/hold", status_code=201)
async def booking_hold(request: HoldRequest) -> JSONResponse:
    del request
    return error_response(403, "AUTH_REQUIRED", "Use the authenticated trip booking API")


@router.post("/booking/confirm")
async def booking_confirm(request: ConfirmRequest) -> JSONResponse:
    del request
    return error_response(403, "AUTH_REQUIRED", "Use the authenticated trip booking API")


@router.post("/booking/cancel")
async def booking_cancel(request: CancelRequest) -> JSONResponse:
    del request
    return error_response(403, "AUTH_REQUIRED", "Use the authenticated trip booking API")
