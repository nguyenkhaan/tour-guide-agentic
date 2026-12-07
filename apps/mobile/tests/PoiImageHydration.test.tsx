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
import { ItineraryResultScreen } from "../src/features/trip/screens/ItineraryResultScreen";
import { TripDraftProvider, useTripDraft } from "../src/features/trip/TripDraftContext";
import { PoiDetailSheet } from "../src/features/trip/components/PoiDetailSheet";
import { TimelineSlotCard } from "../src/features/trip/components/TimelineSlotCard";
import { getItineraryFixture } from "../src/features/trip/fixtures/itineraryFixtures";
import { mockDestinationCatalog } from "../src/features/trip/mockCatalog";
import type { PoiDisplayInfo, SlotContract } from "../src/features/trip/models/itineraryContracts";
import {
  mergeDestinationPoiSummary,
  tripResponseToItineraryResponse
} from "../src/features/trip/models/itineraryContracts";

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
        star_rating_status: "unverified",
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
        star_rating_status: "unverified",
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

    // Slot cards are image-free; hydrated images surface in the POI detail sheet.
    const verifiedUrl = "https://commons.wikimedia.org/wiki/Special:FilePath/Datanla.jpg";
    const hasVerifiedImage = () =>
      screen.UNSAFE_queryAllByType(Image).some((img) => img.props.source?.uri === verifiedUrl);
    await waitFor(() => {
      for (const detailButton of screen.getAllByTestId("timeline-slot-card")) {
        fireEvent.press(detailButton);
        if (hasVerifiedImage()) break;
      }
      expect(hasVerifiedImage()).toBe(true);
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

  it("keeps TimelineSlotCard image-free and falls back cleanly when the PoiDetailSheet <Image> errors", () => {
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

    // 12-ket-qua-lich-trinh: the stop card shows the verified photo on its right edge.
    const cardView = render(
      <TimelineSlotCard
        onOpenDetail={jest.fn()}
        orderNumber={1}
        poi={poi}
        slot={slot}
        violations={[]}
      />
    );
    expect(cardView.UNSAFE_queryAllByType(Image)).toHaveLength(1);

    const sheetView = render(<PoiDetailSheet onClose={jest.fn()} poi={poi} visible />);
    const sheetImage = sheetView.UNSAFE_getByType(Image);
    expect(sheetView.queryAllByText("Tham quan")).toHaveLength(0);
    fireEvent(sheetImage, "error", { nativeEvent: { error: "404" } });
    expect(sheetView.UNSAFE_queryAllByType(Image)).toHaveLength(0);
    // The category fallback banner replaces the broken photo.
    expect(sheetView.getAllByText("Tham quan")).toHaveLength(1);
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
      opening_hours_status: "unverified",
      ticket_price_vnd: null,
      price_status: "unverified",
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

  it("merges and displays rich BE POI metadata fields including height rules, duration range, schedules, and caption_vi", () => {
    const merged = mergeDestinationPoiSummary("nha-trang", {
      poi_id: "nha-trang:poi:010",
      destination_id: "nha-trang",
      name_vi: "Nhà thờ Núi Nha Trang",
      name_en: "Christ the King Cathedral",
      category: "culture",
      lat: 12.2465,
      lon: 109.1887,
      opening_hours: "Mo-Su 05:00-18:00",
      opening_hours_status: "verified",
      opening_hours_scope: "khuôn viên nhà thờ",
      last_entry_time: "17:30",
      reception_hours: "08:00-11:30",
      check_in_time: "14:00",
      check_out_time: "12:00",
      ticket_price_vnd: null,
      price_status: "verified",
      ticket_price_scope: "vé cáp treo",
      star_rating_status: "unverified",
      ticket_price_note: "Miễn phí trẻ dưới 100cm",
      access_status: "open",
      operating_rule_note: "Trang phục lịch sự khi vào lễ đường",
      visit_duration_range_minutes: { min: 45, max: 75, source_id: "src-1" },
      mass_schedule: {
        weekday: ["05:00", "17:00"],
        sunday: ["05:00", "07:00", "16:30"],
        source_id: "src-1"
      },
      source_urls: [],
      ticket_prices: [
        {
          label_vn: "Trẻ em",
          price_vnd: 800_000,
          price_status: "verified",
          source_id: "src-1",
          traveler_group: "child",
          min_height_cm: 100,
          max_height_cm_exclusive: 140
        }
      ],
      images: [],
      avg_visit_minutes: 60,
      tags: ["heritage"],
      source_url: "https://example.org/nha-tho-nui",
      license: "CC BY-SA 4.0",
      verified_at: "2026-11-14",
      primary_image: {
        poi_image_id: "img-nt-1",
        image_url: "https://commons.wikimedia.org/wiki/Special:FilePath/NhaThoNui.jpg",
        image_status: "verified",
        caption_vi: "Toàn cảnh Nhà thờ Đá nhìn từ sân trước",
        source_url: "https://commons.wikimedia.org/wiki/File:NhaThoNui.jpg",
        license: "CC BY-SA 4.0",
        attribution: "Wikimedia Commons",
        verified_at: "2026-11-14"
      }
    });

    const view = render(<PoiDetailSheet onClose={jest.fn()} poi={merged} visible />);

    expect(view.getByTestId("poi-access-status-badge")).toBeTruthy();
    expect(view.getByText("Đang mở cửa")).toBeTruthy();
    expect(view.getByText("Toàn cảnh Nhà thờ Đá nhìn từ sân trước")).toBeTruthy();
    expect(view.getByText(/Phạm vi giờ: khuôn viên nhà thờ/)).toBeTruthy();
    expect(view.getByText(/Nhận khách cuối: 17:30/)).toBeTruthy();
    expect(view.getByText(/Giờ lễ tân: 08:00-11:30/)).toBeTruthy();
    expect(view.getByText(/Nhận phòng: 14:00 · Trả phòng: 12:00/)).toBeTruthy();
    expect(view.getByText("Trẻ em (100–<140 cm): 800.000 VNĐ")).toBeTruthy();
    expect(view.getByText(/Áp dụng: vé cáp treo/)).toBeTruthy();
    expect(view.getByText(/Lưu ý giá vé: Miễn phí trẻ dưới 100cm/)).toBeTruthy();
    expect(view.getByText("45–75 phút")).toBeTruthy();
    expect(view.getByText("Trang phục lịch sự khi vào lễ đường")).toBeTruthy();
    expect(view.getByText(/Ngày thường: 05:00, 17:00/)).toBeTruthy();
    expect(view.getByText(/Chủ nhật: 05:00, 07:00, 16:30/)).toBeTruthy();
  });

  it("preserves null optional POI metadata fields without inventing values and hydrates itinerary_confirmation & embedded day weather", () => {
    const mergedNull = mergeDestinationPoiSummary("da-lat", {
      poi_id: "da-lat:poi:null-meta",
      destination_id: "da-lat",
      name_vi: "Điểm chưa đủ thông tin",
      name_en: "Minimal POI",
      category: "sightseeing",
      lat: 11.94,
      lon: 108.44,
      opening_hours: null,
      opening_hours_status: "unverified",
      opening_hours_scope: null,
      last_entry_time: null,
      reception_hours: null,
      check_in_time: null,
      check_out_time: null,
      ticket_price_vnd: null,
      price_status: "unverified",
      ticket_price_scope: null,
      star_rating_status: "unverified",
      ticket_price_note: null,
      access_status: null,
      operating_rule_note: null,
      visit_duration_range_minutes: null,
      mass_schedule: null,
      source_urls: [],
      ticket_prices: [],
      images: [],
      avg_visit_minutes: null,
      tags: [],
      source_url: null,
      license: null,
      verified_at: "",
      primary_image: null
    });

    expect(mergedNull.ticket_price_vnd).toBeNull();
    expect(mergedNull.opening_hours).toBeNull();
    expect(mergedNull.visit_duration_range_minutes).toBeNull();
    expect(mergedNull.access_status).toBeNull();
    expect(mergedNull.mass_schedule).toBeNull();
    expect(mergedNull.imageCaptionVi).toBeNull();
    expect(mergedNull.imageUrl).toBeNull();

    const sheetView = render(<PoiDetailSheet onClose={jest.fn()} poi={mergedNull} visible />);
    expect(sheetView.getByText("Chưa xác minh giá")).toBeTruthy();
    expect(sheetView.queryByText(/0 VNĐ/)).toBeNull();
    expect(sheetView.queryByTestId("poi-access-status-badge")).toBeNull();

    const embeddedWeather = {
      date: "2026-11-15",
      status: "available" as const,
      temp_min_c: 16,
      temp_max_c: 24,
      precipitation_mm: 0.2,
      weather_code: 2,
      condition_vi: "Ít mây",
      condition_en: "Partly cloudy",
      source: "open-meteo",
      fetched_at: "2026-11-15T00:00:00Z"
    };
    const tripResp = {
      trip_id: "trip-confirm-1",
      destination_id: "da-lat",
      requested_destination: "Đà Lạt",
      title: "Đà Lạt",
      start_date: "2026-11-15",
      end_date: "2026-11-16",
      status: "planned",
      itinerary_confirmation: "draft",
      version: 4,
      planner_rounds: 1,
      created_at: "2026-11-15T00:00:00Z",
      updated_at: "2026-11-15T00:00:00Z",
      expires_at: "2026-11-22T00:00:00Z",
      weather_status: { "2026-11-15": "available" },
      itinerary: {
        ...validFixture.itinerary,
        days: [
          {
            ...validFixture.itinerary.days[0],
            weather: embeddedWeather
          }
        ]
      },
      validation: validFixture.validation
    } as TripResponse;

    const hydrated = tripResponseToItineraryResponse(tripResp);
    expect(hydrated?.status).toBe("draft");
    expect(hydrated?.daily_weather?.["2026-11-15"]).toEqual(embeddedWeather);
  });
});
