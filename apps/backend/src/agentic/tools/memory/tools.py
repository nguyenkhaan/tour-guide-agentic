"""Read projection and server-bound write capability. All writes stay deterministic."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError

from src.agentic.memory.planning import PlannerMemoryPolicy
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.memory.contract import MemoryReadOutput, MemoryWriteOutput
from src.agentic.tools.shared.contract import ToolError, ToolErrorCode
from src.middlewares.auth_middleware import AuthenticatedUser
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import MemoryProposalService
from src.shared.memory_dto import ConfirmMemoryProposalRequest, MemoryItemResponse
from src.shared.trip_profile_dto import TripProfile


@dataclass(frozen=True, repr=False)
class _ConfirmedAction:
    user: AuthenticatedUser
    proposal_id: UUID
    body: ConfirmMemoryProposalRequest
    context: AuthenticatedRunContext
    expires_at: datetime


class MemoryToolSet:
    """Request-scoped capability; never put this object in graph state or tool metadata."""

    def __init__(self, memory: MemoryService) -> None:
        self._memory = memory
        self._proposals: MemoryProposalService | None = None
        self._action: _ConfirmedAction | None = None

    @classmethod
    async def for_user_confirmation(
        cls,
        proposals: MemoryProposalService,
        user: AuthenticatedUser,
        proposal_id: UUID,
        body: ConfirmMemoryProposalRequest,
    ) -> "MemoryToolSet":
        """Called only by FastAPI after validating JWT and receiving the user's save action."""
        entry = proposals.store.read(
            proposal_id, user.user_id, proposals._session(user.jti), proposals.clock()
        )
        if entry.state not in ("pending", "confirmed"):
            raise HTTPException(409, "Memory proposal already has another decision")
        if (
            entry.proposal is not None
            and entry.proposal.requires_sensitive_consent
            and not body.consent_to_sensitive_storage
        ):
            raise HTTPException(422, "Sensitive storage requires separate explicit consent")
        destination = entry.trip_destination
        if destination is None:
            if entry.proposal is not None:
                destination = entry.proposal.destination_id
            elif entry.memory_id is not None:
                destination = (
                    await proposals.memory.get(user.user_id, entry.memory_id)
                ).destination_id
        context = AuthenticatedRunContext(
            user_id=user.user_id,
            trip_id=entry.trip_id,
            destination_id=destination,
            feature="memory",
        )
        expires_at = min(entry.expires_at, user.expires_at) if user.expires_at else entry.expires_at
        tools = cls(proposals.memory)
        tools._proposals = proposals
        tools._action = _ConfirmedAction(
            user, proposal_id, body.model_copy(deep=True), context, expires_at
        )
        return tools

    @property
    def has_write_authorization(self) -> bool:
        return self._action is not None

    @property
    def confirmation_context(self) -> AuthenticatedRunContext:
        if self._action is None:
            raise ToolError("approval_required", "memory_write")
        return self._action.context

    async def read(self, context: AuthenticatedRunContext) -> MemoryReadOutput:
        if context.actor != "planner":
            raise ToolError("permission_denied", "memory_read")
        try:
            snapshot = await self._memory.read_user_preferences(context)
            # Only bounded defaults leave this backend-only projection. No values, sources,
            # visited history, allergy/mobility details or identifiers enter model messages.
            profile = TripProfile(
                destination_id=context.destination_id, route="ask_user", missing_info=["profile"]
            )
            policy = PlannerMemoryPolicy(profile, snapshot)
            locale: Literal["vi", "en"] | None = (
                "vi" if snapshot.locale == "vi" else "en" if snapshot.locale == "en" else None
            )
            return MemoryReadOutput(
                pace_default=policy.effective_profile.pace,
                default_budget_vnd=snapshot.default_budget_vnd,
                locale=locale,
                active_memory_count=len(policy._items),
                has_private_constraints=any(
                    item.sensitivity == "sensitive" or item.kind == "general_note"
                    for item in policy._items
                ),
                requires_preference_confirmation=policy.summary.requires_preference_confirmation,
            )
        except HTTPException as error:
            raise self._tool_error(error, "memory_read") from None
        except ValidationError:
            raise ToolError("invalid_data", "memory_read") from None
        except ToolError:
            raise
        except Exception:
            raise ToolError("unavailable", "memory_read") from None

    async def save_for_user(self, context: AuthenticatedRunContext) -> MemoryItemResponse:
        """Ordinary FastAPI action; returns the private DTO only to its authenticated owner."""
        if context.actor != "planner":
            raise ToolError("permission_denied", "memory_write")
        action = self._action
        if action is None or self._proposals is None:
            raise ToolError("approval_required", "memory_write")
        if context != action.context:
            raise ToolError("permission_denied", "memory_write")
        if self._proposals.clock() >= action.expires_at:
            raise HTTPException(404, "Memory proposal context has expired")
        # Existing confirm performs atomic claim, trip/version checks, conflict selection,
        # consent, TTL, idempotency and rollback; no model can change the bound decision.
        return await self._proposals.confirm(
            action.user.user_id, action.user.jti, action.proposal_id, action.body
        )

    async def write(self, context: AuthenticatedRunContext) -> MemoryWriteOutput:
        try:
            await self.save_for_user(context)
            return MemoryWriteOutput()
        except HTTPException as error:
            raise self._tool_error(error, "memory_write") from None
        except ValidationError:
            raise ToolError("invalid_data", "memory_write") from None
        except ToolError:
            raise
        except Exception:
            raise ToolError("unavailable", "memory_write") from None

    @staticmethod
    def _tool_error(error: HTTPException, source: str) -> ToolError:
        codes: dict[int, ToolErrorCode] = {
            401: "permission_denied",
            403: "permission_denied",
            404: "not_found",
            409: "conflict",
            422: "invalid_data",
        }
        return ToolError(codes.get(error.status_code, "unavailable"), source)
