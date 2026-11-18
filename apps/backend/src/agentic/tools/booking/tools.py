"""Agent-facing booking tools.

The registry exposes these tools to the planner only; reviewers never receive
them. The model schema never carries an ``approval_id``: the server injects it
from the user's explicit approval, and confirm/cancel refuse to run without one.
"""

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException
from langchain_core.tools import StructuredTool

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.booking.contract import (
    BookingOptionOutput,
    CancelBookingArguments,
    CancelBookingOutput,
    ConfirmBookingArguments,
    ConfirmBookingOutput,
    HoldBookingArguments,
    HoldBookingOutput,
    SearchAvailabilityArguments,
    SearchAvailabilityOutput,
)
from src.agentic.tools.shared.contract import ToolError, ToolErrorCode

# Returns the approval_id the user explicitly issued for this action, or None.
ApprovalProvider = Callable[[str], Awaitable[uuid.UUID | None]]


async def _call_service(operation: Awaitable[Any]) -> Any:
    try:
        return await operation
    except HTTPException as error:
        codes: dict[int, ToolErrorCode] = {
            401: "permission_denied",
            403: "permission_denied",
            404: "not_found",
            409: "conflict",
            422: "invalid_data",
        }
        raise ToolError(codes.get(error.status_code, "unavailable"), "mock_booking") from None


class BookingToolSet:
    """Bind booking service calls to an authenticated context (server-side identity)."""

    def __init__(
        self,
        service: Any,
        context: AuthenticatedRunContext | None = None,
        approval_provider: ApprovalProvider | None = None,
    ) -> None:
        self._service = service
        self._context = context
        self._approval_provider = approval_provider

    def for_context(
        self, context: AuthenticatedRunContext | None = None
    ) -> tuple[StructuredTool, ...]:
        effective_context = context or self._context
        if effective_context is None:
            raise ToolError("invalid_data", "booking_tools")
        if effective_context.trip_id is None or effective_context.destination_id is None:
            raise ToolError("invalid_data", "booking_tools")
        run_context = effective_context

        async def search_availability(service_type: str = "stay") -> SearchAvailabilityOutput:
            from typing import Literal, cast

            from src.modules.booking.booking_dto import SearchAvailabilityRequest

            if service_type != "stay":
                raise ToolError("invalid_data", "search_availability")
            result = await _call_service(
                self._service.search_availability(
                    run_context.user_id,
                    run_context.trip_id,
                    SearchAvailabilityRequest(service_type=cast(Literal["stay"], service_type)),
                )
            )
            return SearchAvailabilityOutput(
                destination_id=result.destination_id,
                items=tuple(
                    BookingOptionOutput(
                        option_id=item.option_id,
                        name=item.name,
                        price_vnd=item.price_vnd,
                        cancellation_policy=item.cancellation_policy,
                    )
                    for item in result.items
                ),
            )

        async def hold_booking(option_id: str, idempotency_key: str) -> HoldBookingOutput:
            from src.modules.booking.booking_dto import HoldBookingRequest

            result = await _call_service(
                self._service.hold_booking(
                    run_context.user_id,
                    run_context.trip_id,
                    HoldBookingRequest(option_id=option_id, idempotency_key=idempotency_key),
                )
            )
            return HoldBookingOutput(
                destination_id=result.destination_id,
                hold_id=result.hold_id,
                option_id=result.option_id,
                price_vnd=result.price_vnd,
                cancellation_policy=result.cancellation_policy,
                over_budget=result.over_budget,
                expires_at=result.expires_at,
                status="held",
            )

        async def confirm_booking(hold_id: str, idempotency_key: str) -> ConfirmBookingOutput:
            from src.modules.booking.booking_dto import ConfirmBookingRequest

            approval_id = await self._approval("confirm")
            result = await _call_service(
                self._service.confirm_booking(
                    run_context.user_id,
                    run_context.trip_id,
                    ConfirmBookingRequest(
                        hold_id=hold_id,
                        approval_id=approval_id,
                        idempotency_key=idempotency_key,
                    ),
                )
            )
            return ConfirmBookingOutput(
                destination_id=result.destination_id,
                booking_id=result.booking_id,
                hold_id=result.hold_id,
                price_vnd=result.price_vnd,
                status="confirmed",
                synthetic=True,
            )

        async def cancel_booking(booking_id: str, idempotency_key: str) -> CancelBookingOutput:
            from src.modules.booking.booking_dto import CancelBookingRequest

            approval_id = await self._approval("cancel")
            result = await _call_service(
                self._service.cancel_booking(
                    run_context.user_id,
                    run_context.trip_id,
                    CancelBookingRequest(
                        booking_id=booking_id,
                        approval_id=approval_id,
                        idempotency_key=idempotency_key,
                    ),
                )
            )
            return CancelBookingOutput(
                destination_id=result.destination_id,
                booking_id=result.booking_id,
                price_vnd=result.price_vnd,
                status="cancelled",
                synthetic=True,
            )

        return (
            StructuredTool.from_function(
                coroutine=search_availability,
                name="search_availability",
                description="List synthetic booking options for the authenticated trip.",
                args_schema=SearchAvailabilityArguments,
                infer_schema=False,
                metadata={"permission": "read"},
                tags=["booking"],
            ),
            StructuredTool.from_function(
                coroutine=hold_booking,
                name="hold_booking",
                description="Hold a synthetic booking option; not a confirmation.",
                args_schema=HoldBookingArguments,
                infer_schema=False,
                metadata={"permission": "write"},
                tags=["booking"],
            ),
            StructuredTool.from_function(
                coroutine=confirm_booking,
                name="confirm_booking",
                description="Confirm a held booking using the user's server-side approval.",
                args_schema=ConfirmBookingArguments,
                infer_schema=False,
                metadata={"permission": "write"},
                tags=["booking"],
            ),
            StructuredTool.from_function(
                coroutine=cancel_booking,
                name="cancel_booking",
                description="Cancel a confirmed booking using the user's server-side approval.",
                args_schema=CancelBookingArguments,
                infer_schema=False,
                metadata={"permission": "write"},
                tags=["booking"],
            ),
        )

    async def _approval(self, action: str) -> uuid.UUID:
        approval_id = (
            await self._approval_provider(action) if self._approval_provider is not None else None
        )
        if approval_id is None:
            raise ToolError("approval_required", "booking_tools")
        return approval_id
