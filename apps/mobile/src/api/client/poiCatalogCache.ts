type PoiCatalogSource<T> = { getDestinationPois?: (destinationId: string) => Promise<T> };

/**
 * One in-flight/settled request per (API client, destination). The reviewed POI catalog is destination data,
 * identical for every screen, so Home, Plans, Itinerary, Guide and chat share it instead of re-downloading it.
 * Keyed by client instance: a new sign-in builds new clients, so nothing crosses sessions. Failures are evicted
 * so an explicit retry hits the network again.
 */
let caches = new WeakMap<object, Map<string, Promise<unknown>>>();

export function fetchPoiCatalog<T>(api: PoiCatalogSource<T>, destinationId: string): Promise<T> {
  const load = api.getDestinationPois;
  if (typeof load !== "function") return Promise.reject(new Error("POI catalog unavailable"));
  let perClient = caches.get(api);
  if (!perClient) {
    perClient = new Map();
    caches.set(api, perClient);
  }
  const cached = perClient.get(destinationId) as Promise<T> | undefined;
  if (cached) return cached;
  const request = Promise.resolve().then(() => load.call(api, destinationId));
  perClient.set(destinationId, request);
  request.catch(() => { if (perClient!.get(destinationId) === request) perClient!.delete(destinationId); });
  return request;
}

/** Drops every cached catalog (tests, or after a data release is detected). */
export function clearPoiCatalogCache(): void {
  caches = new WeakMap();
}
