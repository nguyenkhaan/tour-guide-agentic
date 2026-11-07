import yaml
from fastapi import APIRouter, Depends, HTTPException

from src.api.dtos.destination import DestinationCatalogResponse
from src.error_models import ErrorEnvelope
from src.services.destination_registry import DestinationRegistry


router = APIRouter(tags=["destinations"])


def get_destination_registry() -> DestinationRegistry:
    try:
        return DestinationRegistry()
    except (OSError, ValueError, yaml.YAMLError):
        raise HTTPException(status_code=503, detail="Destination catalog is unavailable") from None


@router.get(
    "/destinations",
    response_model=DestinationCatalogResponse,
    responses={503: {"model": ErrorEnvelope, "description": "Destination catalog is unavailable"}},
)
async def get_destinations(
    registry: DestinationRegistry = Depends(get_destination_registry),
) -> DestinationCatalogResponse:
    return DestinationCatalogResponse(items=registry.catalog())
