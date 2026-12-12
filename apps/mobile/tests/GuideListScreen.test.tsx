import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { GuideListResponse, TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { GuideListScreen } from "../src/features/guide/screens/GuideListScreen";
import { clearGuideCatalogCache } from "../src/features/guide/guideCatalog";
import { ApiClientError } from "../src/api/client/errors";
import { useUiLanguage } from "../src/config/uiLanguage";
import { Button } from "react-native";

afterEach(cleanup);

const listResponse = (destinationId: string, title: string): GuideListResponse => ({
  destination_id: destinationId,
  items: [{
    available_languages: ["vi", "en"],
    category: "Cafe",
    destination_id: destinationId,
    doc_id: `${destinationId}-cafe-1`,
    excerpt: "Một điểm dừng chân đã được kiểm duyệt.",
    kind: "poi",
    language: "vi",
    poi_id: `${destinationId}-poi-1`,
    primary_image: null,
    source: { retrieved_at: "2026-11-17", source_id: "source-1", url: "https://example.com" },
    tags: ["cafe"],
    title
  }]
});

function renderGuide(api: Partial<TourGuideApi>) {
  const navigation = { navigate: jest.fn(), goBack: jest.fn(), getParent: jest.fn() };
  render(
    <AuthProvider api={api as never}>
      <GuideListScreen navigation={navigation as never} route={{ key: "guide", name: "GuideList" } as never} />
    </AuthProvider>
  );
  return navigation;
}

it("loads both destinations, filters without Vietnamese diacritics, and opens detail", async () => {
  const listGuideEntries = jest.fn((destinationId: string) => Promise.resolve(
    listResponse(destinationId, destinationId === "da-lat" ? "Datanla Coffee" : "Bãi biển Nha Trang")
  ));
  const navigation = renderGuide({ listGuideEntries });

  expect(await screen.findByTestId("guide-card-da-lat-cafe-1")).toBeTruthy();
  expect(screen.getByTestId("guide-card-nha-trang-cafe-1")).toBeTruthy();
  expect(listGuideEntries).toHaveBeenCalledWith("da-lat", { language: "vi", kind: "poi", limit: 50 });
  expect(listGuideEntries).toHaveBeenCalledWith("nha-trang", { language: "vi", kind: "poi", limit: 50 });

  fireEvent.changeText(screen.getByLabelText("Tìm địa điểm"), "datanla");
  expect(screen.getByTestId("guide-card-da-lat-cafe-1")).toBeTruthy();
  await waitFor(() => expect(screen.queryByText("Bãi biển Nha Trang")).toBeNull());

  fireEvent.press(screen.getByTestId("guide-card-da-lat-cafe-1"));
  expect(navigation.navigate).toHaveBeenCalledWith("GuideDetail", {
    destinationId: "da-lat",
    docId: "da-lat-cafe-1",
    language: "vi"
  });
});

it("requests English content from both destinations when the language toggle is used", async () => {
  const listGuideEntries = jest.fn((destinationId: string) => Promise.resolve(
    listResponse(destinationId, destinationId === "da-lat" ? "Datanla Coffee" : "Nha Trang Beach")
  ));
  renderGuide({ listGuideEntries });
  expect(await screen.findByTestId("guide-card-da-lat-cafe-1")).toBeTruthy();
  fireEvent.press(screen.getByTestId("guide-language-toggle-en"));
  await waitFor(() => expect(listGuideEntries).toHaveBeenCalledWith("da-lat", { language: "en", kind: "poi", limit: 50 }));
  expect(listGuideEntries).toHaveBeenCalledWith("nha-trang", { language: "en", kind: "poi", limit: 50 });
});

it("changes interface language without changing the guide content language", async () => {
  const listGuideEntries = jest.fn((destinationId: string) => Promise.resolve(listResponse(destinationId, "Địa điểm")));
  function ChangeUiLanguage() { const { setLanguage } = useUiLanguage(); return <Button title="Change interface" onPress={() => setLanguage("en")} />; }
  const navigation = { navigate: jest.fn(), goBack: jest.fn(), getParent: jest.fn() };
  render(<AuthProvider api={{ listGuideEntries } as never}><ChangeUiLanguage /><GuideListScreen navigation={navigation as never} route={{ key: "guide", name: "GuideList" } as never} /></AuthProvider>);
  await screen.findByTestId("guide-card-da-lat-cafe-1");
  fireEvent.press(screen.getByText("Change interface"));
  expect(screen.getByRole("header", { name: "Guide" })).toBeTruthy();
  expect(listGuideEntries).toHaveBeenCalledTimes(2);
  expect(screen.getByTestId("guide-language-toggle-vi").props.accessibilityState.selected).toBe(true);
});

it("uses the licensed catalog primary image when the guide entry has none, and labels categories in Vietnamese", async () => {
  clearGuideCatalogCache();
  const listGuideEntries = jest.fn((destinationId: string) => Promise.resolve({ ...listResponse(destinationId, `Điểm ${destinationId}`), items: listResponse(destinationId, `Điểm ${destinationId}`).items.map((item) => ({ ...item, category: "sightseeing" })) }));
  const getDestinationPois = jest.fn((destinationId: string) => Promise.resolve({
    destination_id: destinationId,
    bounds: null,
    items: [{ poi_id: `${destinationId}-poi-1`, destination_id: destinationId, name_vi: "Điểm", name_en: "Place", category: "sightseeing", primary_image: { image_url: `https://upload.example/${destinationId}.jpg`, image_status: "verified", license: "CC BY-SA 4.0", source_url: "https://commons.example" } }]
  }));
  renderGuide({ listGuideEntries, getDestinationPois } as never);

  const image = await screen.findByTestId("guide-image-da-lat-cafe-1");
  expect(image.findByProps({ accessibilityLabel: "Điểm da-lat" }).props.source).toMatchObject({ uri: "https://upload.example/da-lat.jpg" });
  fireEvent.press(screen.getByText("Mọi loại"));
  expect(screen.getAllByText("Tham quan").length).toBeGreaterThan(0);
  expect(screen.queryByText("sightseeing")).toBeNull();
});

it("falls back to catalog-only cards when the guide API fails", async () => {
  clearGuideCatalogCache();
  const listGuideEntries = jest.fn().mockRejectedValue(new ApiClientError("server", "boom", 500));
  const getDestinationPois = jest.fn((destinationId: string) => Promise.resolve({ destination_id: destinationId, bounds: null, items: [{ poi_id: `${destinationId}:poi:001`, destination_id: destinationId, name_vi: `Địa điểm ${destinationId}`, name_en: "Place", category: "restaurant", primary_image: null }] }));
  renderGuide({ listGuideEntries, getDestinationPois } as never);

  expect(await screen.findByText("Địa điểm da-lat")).toBeTruthy();
  expect(screen.getByText(/Nội dung chi tiết chưa tải được/)).toBeTruthy();
  expect(screen.queryByTestId("demo-banner")).toBeNull();
});

it("shows the current guide photo in list cards even when the cached catalog has an older photo", async () => {
  clearGuideCatalogCache();
  const listGuideEntries = jest.fn((destinationId: string) => {
    const response = listResponse(destinationId, `Điểm ${destinationId}`);
    response.items[0]!.primary_image = { image_url: `https://images.example/${destinationId}-current.jpg`, image_status: "verified", license: "CC BY-SA 4.0" };
    return Promise.resolve(response);
  });
  const getDestinationPois = jest.fn((destinationId: string) => Promise.resolve({
    destination_id: destinationId,
    items: [{ poi_id: `${destinationId}-poi-1`, destination_id: destinationId, name_vi: "Điểm", name_en: "Place", category: "sightseeing", primary_image: { image_url: `https://images.example/${destinationId}-old.jpg`, image_status: "verified", license: "CC BY-SA 4.0" } }]
  }));
  const getGuideEntry = jest.fn();
  renderGuide({ listGuideEntries, getDestinationPois, getGuideEntry } as never);

  for (const destinationId of ["da-lat", "nha-trang"]) {
    const image = await screen.findByTestId(`guide-image-${destinationId}-cafe-1`);
    expect(image.findByProps({ accessibilityLabel: `Điểm ${destinationId}` }).props.source).toMatchObject({ uri: `https://images.example/${destinationId}-current.jpg` });
  }
  expect(getGuideEntry).not.toHaveBeenCalled();
});

it("keeps real catalog places visible when only one destination has guide articles", async () => {
  clearGuideCatalogCache();
  const listGuideEntries = jest.fn((destinationId: string) => destinationId === "da-lat" ? Promise.resolve(listResponse(destinationId, "Bài viết Đà Lạt")) : Promise.reject(new ApiClientError("server", "unavailable", 500)));
  const getDestinationPois = jest.fn((destinationId: string) => Promise.resolve({ destination_id: destinationId, items: [{ poi_id: `${destinationId}-poi-1`, destination_id: destinationId, name_vi: `Địa điểm ${destinationId}`, name_en: "Place", category: "restaurant", primary_image: null }] }));
  renderGuide({ listGuideEntries, getDestinationPois } as never);
  expect(await screen.findByText("Bài viết Đà Lạt")).toBeTruthy();
  expect(screen.getByText("Địa điểm nha-trang")).toBeTruthy();
  expect(screen.getByText("Tải lại nội dung")).toBeTruthy();
});
