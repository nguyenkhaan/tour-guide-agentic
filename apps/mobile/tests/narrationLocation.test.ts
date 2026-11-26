import * as Location from "expo-location";

import type { DestinationPoiSummary } from "../src/api/client/tourGuideApi";
import { nearbyPoiIds } from "../src/features/guide/narrationLocation";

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
