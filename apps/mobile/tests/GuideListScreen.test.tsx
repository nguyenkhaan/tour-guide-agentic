import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { GuideListResponse, TourGuideApi } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { GuideListScreen } from "../src/features/guide/GuideListScreen";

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
  expect(listGuideEntries).toHaveBeenCalledWith("da-lat", { language: "vi", kind: "poi", limit: 100 });
  expect(listGuideEntries).toHaveBeenCalledWith("nha-trang", { language: "vi", kind: "poi", limit: 100 });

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
  fireEvent.press(screen.getByTestId("guide-language-toggle"));
  await waitFor(() => expect(listGuideEntries).toHaveBeenCalledWith("da-lat", { language: "en", kind: "poi", limit: 100 }));
  expect(listGuideEntries).toHaveBeenCalledWith("nha-trang", { language: "en", kind: "poi", limit: 100 });
});
