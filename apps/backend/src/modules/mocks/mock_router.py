"""Deterministic HTTP mocks for local tests and fault-injection demos."""

import asyncio
from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry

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
    if not supported_destination(destination_id):
        return error_response(404, "DESTINATION_NOT_FOUND", "Destination is not in the registry")
    return JSONResponse(
        status_code=200,
        content={
            "destination_id": destination_id,
            "synthetic": True,
            "items": [
                {
                    "option_id": f"{destination_id}:stay:synthetic-001",
                    "name": f"Synthetic stay in {destination_id}",
                    "price_vnd": 900_000,
                    "synthetic": True,
                }
            ],
        },
    )


@router.post("/booking/hold", status_code=201)
async def booking_hold(request: HoldRequest) -> JSONResponse:
    if not supported_destination(request.destination_id):
        return error_response(404, "DESTINATION_NOT_FOUND", "Destination is not in the registry")
    if not request.option_id.startswith(f"{request.destination_id}:"):
        return error_response(
            422, "DESTINATION_MISMATCH", "Option belongs to a different destination"
        )
    return JSONResponse(
        status_code=201,
        content={
            "destination_id": request.destination_id,
            "hold_id": f"hold:{request.option_id}",
            "status": "held",
            "synthetic": True,
        },
    )


def approval_required(request: ApprovalRequest) -> JSONResponse | None:
    if not request.approval_id or not request.approval_id.strip():
        return error_response(
            403, "APPROVAL_REQUIRED", "approval_id is required for this operation"
        )
    return None


@router.post("/booking/confirm")
async def booking_confirm(request: ConfirmRequest) -> JSONResponse:
    denied = approval_required(request)
    if denied:
        return denied
    return JSONResponse(
        status_code=200,
        content={
            "booking_id": request.hold_id.replace("hold:", "booking:", 1),
            "status": "confirmed",
            "approval_id": request.approval_id,
            "synthetic": True,
        },
    )


@router.post("/booking/cancel")
async def booking_cancel(request: CancelRequest) -> JSONResponse:
    denied = approval_required(request)
    if denied:
        return denied
    return JSONResponse(
        status_code=200,
        content={
            "booking_id": request.booking_id,
            "status": "cancelled",
            "approval_id": request.approval_id,
            "synthetic": True,
        },
    )
