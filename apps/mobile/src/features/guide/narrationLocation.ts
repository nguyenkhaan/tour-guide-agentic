import * as Location from "expo-location";

import type { DestinationPoiSummary } from "../../api/client/tourGuideApi";

export type NearbyPoiSuggestion = {
  poi_id: string;
  distance_meters: number;
};

export const FAR_FROM_DESTINATION_METERS = 50_000;

const EARTH_RADIUS_METERS = 6_371_000;

export function formatNearbyDistance(meters: number): string {
  if (meters < 50) return "< 50 m";
  if (meters < 1000) return `~${Math.round(meters / 10) * 10} m`;
  if (meters < 10_000) return `~${(meters / 1000).toFixed(1).replace(".", ",")} km`;
  return `~${Math.round(meters / 1000)} km`;
}

/** Called only after the in-app explanation has been accepted. Coordinates never leave this function. */
export async function nearbyPois(pois: DestinationPoiSummary[]): Promise<NearbyPoiSuggestion[]> {
  const permission = await Location.requestForegroundPermissionsAsync();
  if (!permission.granted) throw new Error("location_denied");
  const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
  const radians = (value: number) => (value * Math.PI) / 180;
  const distanceMeters = (poi: DestinationPoiSummary) => {
    const dLat = radians(poi.lat - position.coords.latitude);
    const dLon = radians(poi.lon - position.coords.longitude);
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos(radians(position.coords.latitude)) * Math.cos(radians(poi.lat)) * Math.sin(dLon / 2) ** 2;
    return Math.round(2 * EARTH_RADIUS_METERS * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
  };
  return pois
    .map((poi) => ({ poi_id: poi.poi_id, distance_meters: distanceMeters(poi) }))
    .sort((a, b) => a.distance_meters - b.distance_meters)
    .slice(0, 5);
}

/** Returns only ordered POI identifiers without coordinates. */
export async function nearbyPoiIds(pois: DestinationPoiSummary[]): Promise<string[]> {
  return (await nearbyPois(pois)).map((item) => item.poi_id);
}
