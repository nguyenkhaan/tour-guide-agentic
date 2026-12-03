from datetime import date, datetime
from zoneinfo import ZoneInfo

import yaml
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.tools.check_restricted_area.tool import CheckRestrictedAreaTool
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastRequest,
    is_within_forecast_window,
    summarize_weather_day,
    unavailable_weather_day,
)
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.tools.shared.poi_catalog import require_poi
from src.db import get_db
from src.error_models import ErrorEnvelope
from src.models import PoiImageModel, PoiImageStatus
from src.services.destination_registry import DestinationRegistry
from src.shared.destination_dto import (
    DestinationCatalogResponse,
    DestinationId,
    DestinationPoiCatalogResponse,
    DestinationPoiImageSummary,
    DestinationPoiSummary,
    DestinationRestrictionCatalogResponse,
    DestinationRestrictionPoint,
    DestinationRestrictionSummary,
    DestinationRoutePathItem,
    DestinationRoutePathsRequest,
    DestinationRoutePathsResponse,
    DestinationWeatherResponse,
)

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


def _to_catalog_primary_image(poi: DestinationPoiSummary) -> DestinationPoiImageSummary | None:
    image = next((item for item in poi.images if item.is_primary), None)
    if image is None:
        return None
    source = next((item for item in poi.source_urls if item.source_id == image.source_id), None)
    if source is None:
        return None
    if source.status != "approved" or source.license is None:
        return DestinationPoiImageSummary(
            source_url=source.url,
            license=source.license,
            image_status="unverified",
        )
    return DestinationPoiImageSummary(
        image_url=image.url,
        source_url=source.url,
        license=source.license,
        image_status="verified",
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
        image_summary = _to_verified_primary_image(row, destination_id)
        if image_summary is not None:
            primary_by_poi[row.poi_id] = image_summary

    items: list[DestinationPoiSummary] = []
    for poi in poi_dicts:
        summary = DestinationPoiSummary.model_validate(poi)
        items.append(
            summary.model_copy(
                update={
                    "primary_image": primary_by_poi.get(summary.poi_id)
                    or _to_catalog_primary_image(summary)
                }
            )
        )
    return DestinationPoiCatalogResponse(
        destination_id=manifest.destination_id,
        bounds=manifest.bounds,
        items=items,
    )


def _route_item_from_output(output: TravelTimeOutput) -> DestinationRoutePathItem:
    coords = (
        list(output.route_coordinates)
        if output.route_coordinates is not None and len(output.route_coordinates) >= 2
        else None
    )
    return DestinationRoutePathItem(
        from_poi_id=output.from_poi_id,
        to_poi_id=output.to_poi_id,
        mode=output.mode,
        path_status="verified" if coords is not None else "unavailable",
        route_coordinates=coords,
        distance_m=output.distance_meters,
        travel_minutes=output.minutes,
        source=output.source,
        source_url=str(output.source_url) if output.source_url else None,
        calculated_at=output.calculated_at,
    )


@router.post(
    "/destinations/{destination_id}/route-paths",
    response_model=DestinationRoutePathsResponse,
    responses={
        404: {"model": ErrorEnvelope, "description": "Destination not found"},
        422: {"model": ErrorEnvelope, "description": "Invalid POI or route leg"},
        503: {"model": ErrorEnvelope, "description": "Destination catalog is unavailable"},
    },
)
async def post_destination_route_paths(
    destination_id: DestinationId,
    payload: DestinationRoutePathsRequest,
    registry: DestinationRegistry = Depends(get_destination_registry),
) -> DestinationRoutePathsResponse:
    try:
        manifest = registry.get(destination_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Destination not found") from None

    for leg in payload.legs:
        for poi_id in (leg.from_poi_id, leg.to_poi_id):
            try:
                require_poi(registry, manifest.destination_id, poi_id)
            except ToolError as error:
                if error.code == "not_found":
                    raise HTTPException(
                        status_code=422,
                        detail="POI does not belong to destination catalog",
                    ) from None
                raise HTTPException(
                    status_code=503,
                    detail="Destination catalog is unavailable",
                ) from None

    tool = TravelTimeTool(registry, ProviderHttpClient())
    items: list[DestinationRoutePathItem] = []
    for leg in payload.legs:
        request = TravelTimeRequest(
            destination_id=manifest.destination_id,
            from_poi_id=leg.from_poi_id,
            to_poi_id=leg.to_poi_id,
            mode=leg.mode,
        )
        try:
            cached = tool.cached_matrix_entry(request)
        except ToolError:
            cached = None

        if (
            cached is not None
            and cached.route_coordinates is not None
            and len(cached.route_coordinates) >= 2
        ):
            items.append(_route_item_from_output(cached))
            continue

        try:
            result = await tool(request)
        except ToolError:
            items.append(
                DestinationRoutePathItem(
                    from_poi_id=leg.from_poi_id,
                    to_poi_id=leg.to_poi_id,
                    mode=leg.mode,
                    path_status="unavailable",
                    route_coordinates=None,
                )
            )
            continue

        items.append(_route_item_from_output(result))

    return DestinationRoutePathsResponse(
        destination_id=manifest.destination_id,
        items=items,
    )


@router.get(
    "/destinations/{destination_id}/weather",
    response_model=DestinationWeatherResponse,
    responses={
        404: {"model": ErrorEnvelope, "description": "Destination not found"},
        503: {"model": ErrorEnvelope, "description": "Destination catalog is unavailable"},
    },
)
async def get_destination_weather(
    destination_id: DestinationId,
    target_date: date | None = Query(default=None),
    registry: DestinationRegistry = Depends(get_destination_registry),
) -> DestinationWeatherResponse:
    try:
        manifest = registry.get(destination_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Destination not found") from None

    resolved_date = target_date or datetime.now(ZoneInfo(manifest.timezone)).date()
    if not is_within_forecast_window(manifest.timezone, resolved_date):
        return DestinationWeatherResponse(
            destination_id=manifest.destination_id,
            weather=unavailable_weather_day(resolved_date, status="out_of_window"),
        )

    tool = WeatherForecastTool(registry, ProviderHttpClient())
    try:
        forecast = await tool(
            WeatherForecastRequest(
                destination_id=manifest.destination_id,
                date=resolved_date,
            )
        )
    except ToolError:
        return DestinationWeatherResponse(
            destination_id=manifest.destination_id,
            weather=unavailable_weather_day(resolved_date, status="unavailable"),
        )

    return DestinationWeatherResponse(
        destination_id=manifest.destination_id,
        weather=summarize_weather_day(forecast),
    )


@router.get(
    "/destinations/{destination_id}/restrictions",
    response_model=DestinationRestrictionCatalogResponse,
    responses={
        404: {"model": ErrorEnvelope, "description": "Destination not found"},
        503: {"model": ErrorEnvelope, "description": "Destination catalog is unavailable"},
    },
)
async def get_destination_restrictions(
    destination_id: DestinationId,
    registry: DestinationRegistry = Depends(get_destination_registry),
) -> DestinationRestrictionCatalogResponse:
    try:
        manifest = registry.get(destination_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Destination not found") from None

    try:
        active_areas = CheckRestrictedAreaTool(registry).list_active_areas(manifest.destination_id)
    except ToolError:
        raise HTTPException(
            status_code=503, detail="Destination restriction catalog is unavailable"
        ) from None

    items = [
        DestinationRestrictionSummary(
            area_id=area.area_id,
            destination_id=area.destination_id,
            name=area.name or area.area_id,
            type=area.type,
            status="active",
            warning_level=area.warning_level,
            warning_description=area.warning_description,
            geometry_type="polygon" if area.geometry_type == "polygon" else "circle",
            center=(
                DestinationRestrictionPoint(lat=area.center.lat, lon=area.center.lon)
                if area.center is not None
                else None
            ),
            radius_meters=area.radius_meters if area.geometry_type == "circle" else None,
            polygon=(
                [DestinationRestrictionPoint(lat=pt.lat, lon=pt.lon) for pt in area.polygon]
                if area.geometry_type == "polygon" and area.polygon is not None
                else None
            ),
            effective_from=area.effective_from,
            effective_until=area.effective_until,
            source_url=str(area.source_url),
        )
        for area in active_areas
    ]
    return DestinationRestrictionCatalogResponse(
        destination_id=manifest.destination_id,
        items=items,
    )
