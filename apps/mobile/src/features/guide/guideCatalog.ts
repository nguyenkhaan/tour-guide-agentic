import type {
  DestinationPoiImageSummary,
  DestinationPoiSummary,
  GuideEntryDetail,
  GuideEntrySummary,
  GuideLanguage,
  TourGuideApi
} from "../../api/client/tourGuideApi";
import type { components } from "../../api/generated/schema";
import { ApiClientError, asApiClientError, type ApiErrorKind } from "../../api/client/errors";

type GuideSource = components["schemas"]["GuideSource"];

export const GUIDE_DESTINATIONS = ["da-lat", "nha-trang"] as const;

const destinationLabels: Record<string, string> = { "da-lat": "Đà Lạt", "nha-trang": "Nha Trang" };

/** Display name for a destination id; unknown ids get a neutral label instead of the raw id. */
export function destinationLabel(destinationId: string): string {
  return destinationLabels[destinationId] ?? "Điểm đến";
}

/** One card in the guide list, built from a guide entry, a catalog POI or the labeled demo fixture. */
export type GuideCardItem = {
  key: string;
  destinationId: string;
  /** Route param only; never rendered. */
  docId: string;
  title: string;
  excerpt: string | null;
  category: string | null;
  image: DestinationPoiImageSummary | null;
  languages: GuideLanguage[];
  sourceLicense: string | null;
  searchText: string;
};

type CatalogApi = Pick<TourGuideApi, "getDestinationPois">;

const catalogCache = new Map<string, Promise<DestinationPoiSummary[]>>();
const docPoiIndex = new Map<string, string>();

/** Loads the public POI catalog once per destination (in-memory); failed loads are not cached. */
export function loadDestinationCatalog(api: Partial<CatalogApi>, destinationId: string): Promise<DestinationPoiSummary[]> {
  const cached = catalogCache.get(destinationId);
  if (cached) return cached;
  if (!api.getDestinationPois) return Promise.reject(new ApiClientError("unavailable", "catalog unavailable"));
  const request = api.getDestinationPois(destinationId).then((response) => response.items ?? []);
  catalogCache.set(destinationId, request);
  request.catch(() => catalogCache.delete(destinationId));
  return request;
}

export function clearGuideCatalogCache(): void {
  catalogCache.clear();
  docPoiIndex.clear();
}

export function rememberGuidePoi(destinationId: string, docId: string, poiId: string | null | undefined): void {
  if (poiId) docPoiIndex.set(`${destinationId}|${docId}`, poiId);
}

/** Finds the catalog POI for a guide route: by the remembered doc→POI link, or a POI id used as doc id. */
export function findCatalogPoiForDoc(items: DestinationPoiSummary[], destinationId: string, docId: string): DestinationPoiSummary | null {
  const poiId = docPoiIndex.get(`${destinationId}|${docId}`) ?? docId;
  return items.find((item) => item.poi_id === poiId) ?? null;
}

/** Error kind for a failed or missing guide call; a missing wrapper method counts as unavailable. */
export function guideErrorKind(reason: unknown): ApiErrorKind {
  return asApiClientError(reason).kind;
}

export function missingGuideApi(): Promise<never> {
  return Promise.reject(new ApiClientError("unavailable", "guide unavailable"));
}

/** Kinds where the screen may fall back to catalog data or the labeled demo instead of an error card. */
export function canFallBack(kind: ApiErrorKind): boolean {
  return kind === "unavailable" || kind === "server" || kind === "unexpected";
}

function imageKey(url: string): string {
  const clean = url.split("?")[0] ?? url;
  let decoded: string;
  try { decoded = decodeURIComponent(clean); } catch { decoded = clean; }
  const thumb = /\/thumb\/[0-9a-f]\/[0-9a-f]{2}\/([^/]+)\//i.exec(decoded);
  const filePath = /Special:FilePath\/([^/]+)$/i.exec(decoded);
  const name = thumb?.[1] ?? filePath?.[1] ?? decoded.split("/").pop() ?? decoded;
  return name.replace(/[\s_]+/g, " ").toLowerCase();
}

/** Keeps images that have a URL, dropping repeats of the same file (thumbnail vs. full-size URL). */
export function uniqueImages(images: Array<DestinationPoiImageSummary | null | undefined>): DestinationPoiImageSummary[] {
  const seen = new Set<string>();
  const result: DestinationPoiImageSummary[] = [];
  for (const image of images) {
    const url = image?.image_url?.trim();
    if (!image || !url) continue;
    const key = imageKey(url);
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(image);
  }
  return result;
}

export function normalizeSearch(value: string): string {
  return value.toLocaleLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/g, "d");
}

export function cardFromGuideEntry(entry: GuideEntrySummary, catalogPoi: DestinationPoiSummary | null): GuideCardItem {
  const names = catalogPoi ? `${catalogPoi.name_vi} ${catalogPoi.name_en}` : "";
  return {
    key: `${entry.destination_id}-${entry.doc_id}`,
    destinationId: entry.destination_id,
    docId: entry.doc_id,
    title: entry.title,
    excerpt: entry.excerpt || null,
    category: entry.category ?? catalogPoi?.category ?? null,
    image: catalogPoi?.primary_image?.image_url ? catalogPoi.primary_image : entry.primary_image ?? null,
    languages: entry.available_languages,
    sourceLicense: entry.source.license ?? null,
    searchText: normalizeSearch(`${entry.title} ${entry.excerpt} ${names} ${(entry.tags ?? []).join(" ")}`)
  };
}

export function cardFromCatalogPoi(poi: DestinationPoiSummary, language: GuideLanguage): GuideCardItem {
  const title = language === "en" ? poi.name_en : poi.name_vi;
  return {
    key: `${poi.destination_id}-${poi.poi_id}`,
    destinationId: poi.destination_id,
    docId: poi.poi_id,
    title,
    excerpt: null,
    category: poi.category,
    image: poi.primary_image ?? null,
    languages: ["vi", "en"],
    sourceLicense: poi.primary_image?.license ?? null,
    searchText: normalizeSearch(`${poi.name_vi} ${poi.name_en} ${(poi.tags ?? []).join(" ")}`)
  };
}

function approvedSources(poi: DestinationPoiSummary): GuideSource[] {
  return poi.source_urls
    .filter((source) => source.status === "approved")
    .map((source) => ({ license: source.license ?? null, license_url: null, retrieved_at: poi.verified_at, source_id: source.source_id, url: source.url }));
}

/** A guide-shaped entry made only from catalog facts; it has no corpus sections. */
export function entryFromCatalogPoi(poi: DestinationPoiSummary, language: GuideLanguage): GuideEntryDetail {
  return {
    available_languages: ["vi", "en"],
    destination_id: poi.destination_id,
    doc_id: poi.poi_id,
    images: poi.primary_image ? [poi.primary_image] : [],
    kind: "poi",
    language,
    poi,
    poi_id: poi.poi_id,
    sections: [],
    sources: approvedSources(poi),
    title: language === "en" ? poi.name_en : poi.name_vi
  };
}

export const NO_GUIDE_DOC = "no_guide_doc";

/**
 * Guide routes may carry a POI id (e.g. opened from an itinerary slot). Resolve it to the
 * guide document for that POI; rejects with NO_GUIDE_DOC when the POI has no approved document.
 */
export async function resolveGuideDocId(api: Partial<Pick<TourGuideApi, "listGuideEntries">>, destinationId: string, docId: string, language: GuideLanguage): Promise<string> {
  if (!docId.includes(":poi:")) return docId;
  if (!api.listGuideEntries) throw new ApiClientError("unavailable", "guide unavailable");
  const page = await api.listGuideEntries(destinationId, { language, kind: "poi", limit: 50 });
  const match = page.items.find((item) => item.poi_id === docId);
  if (!match) throw new ApiClientError("unexpected", NO_GUIDE_DOC, 404);
  rememberGuidePoi(destinationId, match.doc_id, docId);
  return match.doc_id;
}
