const localHttpHosts = new Set(["localhost", "127.0.0.1", "::1", "10.0.2.2"]);

export function getApiBaseUrl(rawUrl = process.env.EXPO_PUBLIC_API_BASE_URL ?? "http://10.0.2.2:8000"): string {
  const url = new URL(rawUrl);
  if (url.protocol !== "https:" && !localHttpHosts.has(url.hostname)) {
    throw new Error("EXPO_PUBLIC_API_BASE_URL must use HTTPS outside local development");
  }
  return url.toString().replace(/\/$/, "");
}
