import * as Location from "expo-location";

import type { DestinationPoiSummary } from "../src/api/client/tourGuideApi";
import { formatNearbyDistance, nearbyPoiIds, nearbyPois } from "../src/features/guide/narrationLocation";

jest.mock("expo-location", () => ({ requestForegroundPermissionsAsync: jest.fn(), getCurrentPositionAsync: jest.fn(), Accuracy: { Balanced: 3 } }));
afterEach(() => jest.clearAllMocks());

it("does not read coordinates when OS permission is denied", async () => {
  jest.mocked(Location.requestForegroundPermissionsAsync).mockResolvedValue({ granted: false } as never);
  await expect(nearbyPoiIds([])).rejects.toThrow("location_denied");
  expect(Location.getCurrentPositionAsync).not.toHaveBeenCalled();
});

it("returns only POI identifiers ordered by proximity, without coordinates", async () => {
  jest.mocked(Location.requestForegroundPermissionsAsync).mockResolvedValue({ granted: true } as never);
  jest.mocked(Location.getCurrentPositionAsync).mockResolvedValue({ coords: { latitude: 12, longitude: 108 } } as never);
  const pois = [{ poi_id: "da-lat:poi:far", lat: 15, lon: 108 }, { poi_id: "da-lat:poi:near", lat: 12.001, lon: 108 }] as DestinationPoiSummary[];
  expect(await nearbyPoiIds(pois)).toEqual(["da-lat:poi:near", "da-lat:poi:far"]);
});

it("returns ordered POI suggestions with local meter distances and without coordinates", async () => {
  jest.mocked(Location.requestForegroundPermissionsAsync).mockResolvedValue({ granted: true } as never);
  jest.mocked(Location.getCurrentPositionAsync).mockResolvedValue({ coords: { latitude: 12, longitude: 108 } } as never);
  const pois = [{ poi_id: "da-lat:poi:far", lat: 15, lon: 108 }, { poi_id: "da-lat:poi:near", lat: 12.001, lon: 108 }] as DestinationPoiSummary[];
  const result = await nearbyPois(pois);
  expect(result).toHaveLength(2);
  expect(result[0].poi_id).toBe("da-lat:poi:near");
  expect(result[0].distance_meters).toBeGreaterThan(100);
  expect(result[0].distance_meters).toBeLessThan(150);
  expect(result[1].poi_id).toBe("da-lat:poi:far");
  expect(result[1].distance_meters).toBeGreaterThan(300_000);
  expect(result[0]).not.toHaveProperty("latitude");
  expect(result[0]).not.toHaveProperty("longitude");
});

it("formats local distances cleanly for Vietnamese display", () => {
  expect(formatNearbyDistance(25)).toBe("< 50 m");
  expect(formatNearbyDistance(124)).toBe("~120 m");
  expect(formatNearbyDistance(1240)).toBe("~1,2 km");
  expect(formatNearbyDistance(62_400)).toBe("~62 km");
});
