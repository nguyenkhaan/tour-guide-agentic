from typing import Annotated

from fastapi import Depends

from src.modules.guide.destination_router import get_destination_registry
from src.modules.guide.guide_service import GuideService
from src.services.destination_registry import DestinationRegistry


def get_guide_service(
    registry: Annotated[DestinationRegistry, Depends(get_destination_registry)],
) -> GuideService:
    return GuideService(registry)
