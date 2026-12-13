import { useEffect, useMemo, useState } from "react";

import type { DestinationPoiCatalog, DestinationPoiImageSummary } from "../../api/client/tourGuideApi";
import { fetchPoiCatalog } from "../../api/client/poiCatalogCache";

export type DestinationCover = { image: DestinationPoiImageSummary; category: string | null };

type PoiSource = { getDestinationPois?: (destinationId: string) => Promise<DestinationPoiCatalog> };

/**
 * Picks a representative photo per destination: the primary image of the first reviewed POI
 * that has one. Missing catalog or images leave the destination without a cover, so callers
 * fall back to a category illustration instead of inventing a picture.
 */
export function useDestinationCovers(api: PoiSource | null | undefined, destinationIds: ReadonlyArray<string>): Record<string, DestinationCover> {
  const [covers, setCovers] = useState<Record<string, DestinationCover>>({});
  const key = useMemo(() => [...new Set(destinationIds)].sort().join("|"), [destinationIds]);

  useEffect(() => {
    const load = api?.getDestinationPois;
    if (!key || typeof load !== "function") return undefined;
    let active = true;
    for (const destinationId of key.split("|")) {
      void Promise.resolve()
        .then(() => fetchPoiCatalog(api!, destinationId))
        .then((catalog) => {
          const poi = catalog?.items?.find((item) => Boolean(item.primary_image?.image_url));
          const image = poi?.primary_image;
          if (!active || !poi || !image) return;
          setCovers((current) => ({ ...current, [destinationId]: { image, category: poi.category ?? null } }));
        })
        .catch(() => undefined);
    }
    return () => { active = false; };
  }, [api, key]);

  return covers;
}
