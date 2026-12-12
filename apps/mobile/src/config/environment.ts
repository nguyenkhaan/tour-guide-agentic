const localHttpHosts = new Set(["localhost", "127.0.0.1", "::1", "[::1]", "10.0.2.2"]);
const privateLanIpv4Pattern =
  /^(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})$/;

function isLocalDevelopmentHost(hostname: string): boolean {
  return localHttpHosts.has(hostname) || privateLanIpv4Pattern.test(hostname);
}

export function getApiBaseUrl(rawUrl = process.env.EXPO_PUBLIC_API_BASE_URL ?? "http://10.0.2.2:4000"): string {
  const url = new URL(rawUrl);
  if (url.protocol !== "https:" && !isLocalDevelopmentHost(url.hostname)) {
    throw new Error("EXPO_PUBLIC_API_BASE_URL must use HTTPS outside local development");
  }
  return url.toString().replace(/\/$/, "");
}

/** Agent calls (intake, planner) can run for minutes; other requests keep the 10 s default. */
export const AGENT_REQUEST_TIMEOUT_MS = 600_000;

/** Optional public Google Maps JS key; without it the map uses Leaflet + OpenStreetMap. */
export const GOOGLE_MAPS_API_KEY: string = process.env.EXPO_PUBLIC_GOOGLE_MAPS_API_KEY ?? "";
export const CARTO_MAPS_API_KEY: string = process.env.EXPO_PUBLIC_CARTO_MAPS_API_KEY ?? "";
