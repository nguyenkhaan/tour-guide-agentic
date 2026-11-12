"""Public UC-01 contracts are defined once in the shared API DTO package."""

from src.api.dtos.trip_profile_request import CreateTripProfileRequest, UpdateTripProfileRequest
from src.api.dtos.trip_profile_response import TripProfileResponse
from src.api.dtos.trip_suggestions import CreateTripSuggestionsRequest, TripSuggestionsResponse

__all__ = [
    "CreateTripProfileRequest",
    "UpdateTripProfileRequest",
    "TripProfileResponse",
    "CreateTripSuggestionsRequest",
    "TripSuggestionsResponse",
]
