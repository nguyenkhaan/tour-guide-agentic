import * as Location from "expo-location";

import type { DestinationPoiSummary } from "../../api/client/tourGuideApi";

/** Called only after the in-app explanation has been accepted. Coordinates never leave this function. */
export async function nearbyPoiIds(pois: DestinationPoiSummary[]): Promise<string[]> {
  const permission = await Location.requestForegroundPermissionsAsync();
  if (!permission.granted) throw new Error("location_denied");
  const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
  const radians = (value: number) => value * Math.PI / 180;
  const distance = (poi: DestinationPoiSummary) => {
    const latitude = radians(poi.lat - position.coords.latitude);
    const longitude = radians(poi.lon - position.coords.longitude);
    return Math.sin(latitude / 2) ** 2 + Math.cos(radians(position.coords.latitude)) * Math.cos(radians(poi.lat)) * Math.sin(longitude / 2) ** 2;
  };
  return [...pois].sort((a, b) => distance(a) - distance(b)).slice(0, 5).map((poi) => poi.poi_id);
}
