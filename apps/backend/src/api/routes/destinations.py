import yaml
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dtos.destination import (
    DestinationCatalogResponse,
    DestinationId,
    DestinationPoiCatalogResponse,
    DestinationPoiImageSummary,
    DestinationPoiSummary,
)
from src.db import get_db
from src.error_models import ErrorEnvelope
from src.models import PoiImageModel, PoiImageStatus
from src.services.destination_registry import DestinationRegistry

router = APIRouter(tags=["destinations"])


def get_destination_registry() -> DestinationRegistry:
    try:
        return DestinationRegistry()
    except (OSError, ValueError, yaml.YAMLError):
        raise HTTPException(status_code=503, detail="Destination catalog is unavailable") from None


def _to_verified_primary_image(
    row: PoiImageModel, destination_id: str
) -> DestinationPoiImageSummary | None:
    if row.destination_id != destination_id or row.image_status != PoiImageStatus.VERIFIED.value:
        return None
    if (
        (row.image_url is None and row.object_key is None)
        or row.source_url is None
        or row.license is None
        or row.verified_at is None
    ):
        return None
    return DestinationPoiImageSummary(
        poi_image_id=row.poi_image_id,
        image_url=row.image_url,
        caption_vi=row.caption_vi,
        caption_en=row.caption_en,
        source_url=row.source_url,
        license=row.license,
        attribution=row.attribution,
        image_status="verified",
        verified_at=row.verified_at,
    )


@router.get(
    "/destinations",
    response_model=DestinationCatalogResponse,
    responses={503: {"model": ErrorEnvelope, "description": "Destination catalog is unavailable"}},
)
async def get_destinations(
    registry: DestinationRegistry = Depends(get_destination_registry),
) -> DestinationCatalogResponse:
    return DestinationCatalogResponse(items=registry.catalog())


@router.get(
    "/destinations/{destination_id}/pois",
    response_model=DestinationPoiCatalogResponse,
    responses={
        404: {"model": ErrorEnvelope, "description": "Destination not found"},
        503: {
            "model": ErrorEnvelope,
            "description": "Destination catalog or database is unavailable",
        },
    },
)
async def get_destination_pois(
    destination_id: DestinationId,
    registry: DestinationRegistry = Depends(get_destination_registry),
    db: AsyncSession = Depends(get_db),
) -> DestinationPoiCatalogResponse:
    try:
        manifest = registry.get(destination_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Destination not found") from None

    try:
        poi_dicts = registry.list_pois(destination_id)
    except (OSError, ValueError, yaml.YAMLError):
        raise HTTPException(status_code=503, detail="Destination catalog is unavailable") from None

    stmt = (
        select(PoiImageModel)
        .where(
            PoiImageModel.destination_id == destination_id,
            PoiImageModel.image_status == PoiImageStatus.VERIFIED.value,
        )
        .order_by(
            PoiImageModel.is_primary.desc(),
            PoiImageModel.display_order.asc(),
        )
    )
    result = await db.execute(stmt)

    primary_by_poi: dict[str, DestinationPoiImageSummary] = {}
    for row in result.scalars().all():
        if row.poi_id in primary_by_poi:
            continue
        summary = _to_verified_primary_image(row, destination_id)
        if summary is not None:
            primary_by_poi[row.poi_id] = summary

    items = [
        DestinationPoiSummary.model_validate(
            {
                **poi,
                "primary_image": primary_by_poi.get(str(poi["poi_id"])),
            }
        )
        for poi in poi_dicts
    ]
    return DestinationPoiCatalogResponse(
        destination_id=manifest.destination_id,
        bounds=manifest.bounds,
        items=items,
    )
