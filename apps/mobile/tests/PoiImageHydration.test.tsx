import React from "react";
import { Image } from "react-native";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import {
  createTourGuideApi,
  type DestinationPoiCatalog,
  type DestinationSummary,
  type TripApi,
  type TripProfileResponse,
  type TripResponse
} from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ItineraryResultScreen } from "../src/features/trip/ItineraryResultScreen";
import { TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";
import { PoiDetailSheet } from "../src/features/trip/components/PoiDetailSheet";
import { TimelineSlotCard } from "../src/features/trip/components/TimelineSlotCard";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";
import type { PoiDisplayInfo, SlotContract } from "../src/features/trip/models/itineraryContracts";

const validFixture = getItineraryFixture("valid", "da-lat");

function createSamplePoiCatalog(destinationId: "da-lat" | "nha-trang"): DestinationPoiCatalog {
  return {
    destination_id: destinationId,
    bounds: { north: 12.0, south: 11.8, east: 108.5, west: 108.4 },
    items: [
      {
        poi_id: "da-lat:poi:001",
        destination_id: destinationId,
        name_vi: "Thác Datanla",
        name_en: "Datanla Waterfall",
        category: "sightseeing",
        lat: 11.902,
        lon: 108.449,
        opening_hours: "Mo-Su 07:30-17:00",
        opening_hours_status: "verified",
        ticket_price_vnd: 120000,
        price_status: "verified",
        source_urls: [],
        ticket_prices: [],
        images: [],
        avg_visit_minutes: 90,
        tags: ["waterfall"],
        source_url: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
        license: "CC BY-SA 4.0",
        verified_at: "2026-11-10",
        primary_image: {
          poi_image_id: "img-datanla-1",
          image_url: "https://commons.wikimedia.org/wiki/Special:FilePath/Datanla.jpg",
          image_status: "verified",
          source_url: "https://commons.wikimedia.org/wiki/File:Datanla.jpg",
          license: "CC BY-SA 4.0",
          attribution: "Wikimedia Commons",
          verified_at: "2026-11-10"
        }
      },
      {
        poi_id: "da-lat:poi:002",
        destination_id: destinationId,
        name_vi: "Ga Đà Lạt",
        name_en: "Da Lat Railway Station",
        category: "culture",
        lat: 11.941,
        lon: 108.455,
        opening_hours: "Mo-Su 07:30-17:00",
        opening_hours_status: "verified",
        ticket_price_vnd: 0,
        price_status: "verified",
        source_urls: [],
        ticket_prices: [],
        images: [],
        avg_visit_minutes: 60,
        tags: ["heritage"],
        source_url: "https://vi.wikipedia.org/wiki/Ga_%C4%90%C3%A0_L%E1%BA%A1t",
        license: "CC BY-SA 4.0",
        verified_at: "2026-11-10",
        primary_image: {
          poi_image_id: "img-ga-2",
          image_url: "https://example.org/unverified-station.jpg",
          image_status: "unverified",
          source_url: "https://example.org/unverified",
          license: "Unknown",
          verified_at: null
        }
      }
    ]
  };
}

function ScreenWithHydrationApi({ tripApi }: { tripApi: TripApi }) {
  const dest: DestinationSummary =
    mockDestinationCatalog.find((d) => d.destination_id === "da-lat") ?? {
      destination_id: "da-lat",
      name_vi: "Đà Lạt",
      name_en: "Da Lat",
      data_version: "2026.11.12",
      timezone: "Asia/Ho_Chi_Minh"
    };

  const mockNavigation = {
    navigate: jest.fn(),
    replace: jest.fn(),
    goBack: jest.fn(),
    setOptions: jest.fn(),
    addListener: jest.fn()
  };

  const mockRoute = {
    key: "itinerary-route",
    name: "ItineraryResult" as const,
    params: { scenario: "valid" as const, initialTab: "timeline" as const }
  };

  function DraftInitializer({ children }: { children: React.ReactNode }) {
    const { updateDraft, resetForDestination } = useTripDraft();
    const initialized = React.useRef(false);
    React.useEffect(() => {
      if (!initialized.current) {
        initialized.current = true;
        resetForDestination(dest);
        updateDraft({
          trip: {
            trip_id: "trip-hydration-1",
            version: 2,
            destination_id: "da-lat",
            status: "planned"
          } as TripProfileResponse,
          startDate: "2026-11-15",
          endDate: "2026-11-17",
          adults: 2,
          itinerary: validFixture
        });
      }
    }, [resetForDestination, updateDraft]);

    return <>{children}</>;
  }

  return (
    <AuthProvider tripApi={tripApi}>
      <TripDraftProvider>
        <DraftInitializer>
          <ItineraryResultScreen
            navigation={mockNavigation as never}
            route={mockRoute as never}
          />
        </DraftInitializer>
      </TripDraftProvider>
    </AuthProvider>
  );
}

describe("Phase 2 Verification: getDestinationPois & POI Image Truthfulness Fallback", () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("getDestinationPois calls GET /api/destinations/{destination_id}/pois and returns typed catalog", async () => {
    const catalog = createSamplePoiCatalog("da-lat");
    const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(catalog), {
        headers: { "content-type": "application/json" },
        status: 200
      })
    );

    const api = createTourGuideApi({ baseUrl: "http://127.0.0.1:4000" });
    const result = await api.getDestinationPois("da-lat");

    expect(result).toEqual(catalog);
    const request = fetchSpy.mock.calls[0][0] as Request;
    expect(request.url).toBe("http://127.0.0.1:4000/api/destinations/da-lat/pois");
    expect(request.method).toBe("GET");
  });

  it("hydrates verified primary_image from tripApi.getDestinationPois and excludes unverified images", async () => {
    const catalog = createSamplePoiCatalog("da-lat");
    const getDestinationPois = jest.fn().mockResolvedValue(catalog);
    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      getTrip: jest.fn().mockResolvedValue({} as TripResponse),
      listTrips: jest.fn().mockResolvedValue({ items: [] }),
      getDestinationPois
    };

    render(<ScreenWithHydrationApi tripApi={tripApi} />);

    await waitFor(() => {
      expect(getDestinationPois).toHaveBeenCalledWith("da-lat");
    });

    await waitFor(() => {
      const images = screen.UNSAFE_queryAllByType(Image);
      expect(
        images.some(
          (img) =>
            img.props.source?.uri ===
            "https://commons.wikimedia.org/wiki/Special:FilePath/Datanla.jpg"
        )
      ).toBe(true);
    });

    const allImages = screen.UNSAFE_queryAllByType(Image);
    expect(
      allImages.some(
        (img) => img.props.source?.uri === "https://example.org/unverified-station.jpg"
      )
    ).toBe(false);
  });

  it("degrades gracefully without crashing when getDestinationPois rejects", async () => {
    const getDestinationPois = jest.fn().mockRejectedValue(new Error("Network timeout"));
    const tripApi: TripApi = {
      getDestinations: jest.fn(),
      createTripProfile: jest.fn(),
      updateTripProfile: jest.fn(),
      createItinerary: jest.fn(),
      getTrip: jest.fn().mockResolvedValue({} as TripResponse),
      listTrips: jest.fn().mockResolvedValue({ items: [] }),
      getDestinationPois
    };

    render(<ScreenWithHydrationApi tripApi={tripApi} />);

    await waitFor(() => {
      expect(getDestinationPois).toHaveBeenCalledWith("da-lat");
    });

    expect(screen.getByTestId("itinerary-result-screen")).toBeTruthy();
    expect(screen.getAllByTestId("timeline-slot-card").length).toBeGreaterThanOrEqual(1);
    expect(screen.UNSAFE_queryAllByType(Image)).toHaveLength(0);
  });

  it("falls back cleanly to category icon/tile when verified <Image> triggers onError in TimelineSlotCard and PoiDetailSheet", () => {
    const slot: SlotContract = {
      slot_id: "slot-err-1",
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      start_time: "08:30",
      end_time: "10:30",
      travel_minutes_from_prev: null,
      walking_distance_m_from_prev: null,
      route_status: "verified",
      cost_vnd: 120000,
      cost_source: "data/destinations/da-lat/pois.yaml",
      price_status: "verified",
      is_outdoor: true,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      note: null
    };
    const poi: PoiDisplayInfo = {
      poi_id: "da-lat:poi:001",
      destination_id: "da-lat",
      name_vi: "Thác Datanla",
      name_en: "Datanla Waterfall",
      category: "sightseeing",
      lat: 11.902,
      lon: 108.449,
      opening_hours: "Mo-Su 07:30-17:00",
      opening_hours_status: "verified",
      ticket_price_vnd: 120000,
      price_status: "verified",
      avg_visit_minutes: 90,
      tags: ["waterfall"],
      source_url: "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-10",
      imageUrl: "https://commons.wikimedia.org/wiki/Special:FilePath/Broken.jpg",
      imageStatus: "verified",
      imageSourceUrl: "https://commons.wikimedia.org/wiki/File:Broken.jpg",
      imageLicense: "CC BY-SA 4.0"
    };

    const cardView = render(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={poi}
        slot={slot}
        violations={[]}
      />
    );
    const cardImage = cardView.UNSAFE_getByType(Image);
    fireEvent(cardImage, "error", { nativeEvent: { error: "404" } });
    expect(cardView.UNSAFE_queryAllByType(Image)).toHaveLength(0);

    const sheetView = render(<PoiDetailSheet onClose={jest.fn()} poi={poi} visible />);
    const sheetImage = sheetView.UNSAFE_getByType(Image);
    expect(sheetView.getAllByText("Tham quan")).toHaveLength(1);
    fireEvent(sheetImage, "error", { nativeEvent: { error: "404" } });
    expect(sheetView.UNSAFE_queryAllByType(Image)).toHaveLength(0);
    expect(sheetView.getAllByText("Tham quan")).toHaveLength(2);
  });

  it("renders unverified price without zero", () => {
    const poi: PoiDisplayInfo = {
      poi_id: "nha-trang:poi:003",
      destination_id: "nha-trang",
      name_vi: "VinWonders Nha Trang",
      name_en: "VinWonders Nha Trang",
      category: "sightseeing",
      lat: 12.2189,
      lon: 109.2436,
      opening_hours: null,
      opening_hours_status: "source_listed",
      ticket_price_vnd: null,
      price_status: "source_listed",
      avg_visit_minutes: null,
      tags: [],
      source_url: "https://example.org/source",
      license: "",
      verified_at: "2026-11-14"
    };

    const view = render(<PoiDetailSheet onClose={jest.fn()} poi={poi} visible />);

    expect(view.getByText("Chưa xác minh giá")).toBeTruthy();
    expect(view.queryByText(/0 VNĐ/)).toBeNull();
  });

  it("renders each verified price tier without collapsing the table", () => {
    const poi = {
      poi_id: "nha-trang:poi:003",
      destination_id: "nha-trang",
      name_vi: "VinWonders Nha Trang",
      name_en: "VinWonders Nha Trang",
      category: "sightseeing",
      lat: 12.2189,
      lon: 109.2436,
      opening_hours: null,
      opening_hours_status: "unverified",
      ticket_price_vnd: null,
      price_status: "verified",
      ticket_prices: [
        { label_vn: "Người lớn", price_vnd: 1_050_000, price_status: "verified" },
        { label_vn: "Trẻ em", price_vnd: 800_000, price_status: "verified" }
      ],
      avg_visit_minutes: null,
      tags: [],
      source_url: "https://example.org/source",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-14"
    } as unknown as PoiDisplayInfo;

    const view = render(<PoiDetailSheet onClose={jest.fn()} poi={poi} visible />);

    expect(view.getByText("Người lớn: 1.050.000 VNĐ")).toBeTruthy();
    expect(view.getByText("Trẻ em: 800.000 VNĐ")).toBeTruthy();
  });
});
