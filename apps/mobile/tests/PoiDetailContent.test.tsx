import { within, render, screen } from "@testing-library/react-native";
import { Image } from "react-native";

import type { DestinationPoiImageSummary, GuideEntryDetail } from "../src/api/client/tourGuideApi";
import { PoiDetailContent } from "../src/features/trip/components/PoiDetailContent";

it("keeps missing facts compact instead of rendering a large warning panel", () => {
  const entry = {
    available_languages: ["vi"], destination_id: "nha-trang", doc_id: "poi", kind: "poi", language: "vi", poi_id: "poi", sections: [], sources: [], title: "Bãi biển Nha Trang", poi: {
      destination_id: "nha-trang", poi_id: "poi", name_vi: "Bãi biển Nha Trang", name_en: "Nha Trang Beach", category: "Biển", images: [], lat: 12, lon: 109, opening_hours_status: "unverified", price_status: "unverified", star_rating_status: "unverified", source_urls: [], ticket_prices: [], verified_at: "2026-11-17T00:00:00Z"
    }
  } as GuideEntryDetail;
  render(<PoiDetailContent entry={entry} language="vi" />);
  expect(within(screen.getByTestId("poi-fact-hours")).getByText("Chưa xác minh")).toBeTruthy();
  expect(within(screen.getByTestId("poi-fact-price")).getByText("Chưa xác minh")).toBeTruthy();
  expect(screen.queryByText("Có 5 lưu ý về lịch trình")).toBeNull();
});

const currentImage: DestinationPoiImageSummary = {
  image_url: "https://static.vinwonders.com/production/thac-pongour-1.jpg",
  image_status: "verified",
  source_url: "https://vinwonders.com/vi/wonderpedia/news/thac-pongour-da-lat/",
  license: "CC BY-SA 4.0"
};

const oldCatalogImage: DestinationPoiImageSummary = {
  ...currentImage,
  image_url: "https://commons.wikimedia.org/wiki/Special:FilePath/OldPongour.jpg"
};

function imageEntry(): GuideEntryDetail {
  return {
    available_languages: ["vi"], destination_id: "da-lat", doc_id: "pongour", kind: "poi", language: "vi", poi_id: "da-lat:poi:018", sections: [], sources: [], title: "Thác Pongour",
    images: [currentImage],
    poi: {
      destination_id: "da-lat", poi_id: "da-lat:poi:018", name_vi: "Thác Pongour", name_en: "Pongour Waterfall", category: "sightseeing", images: [], lat: 11.69, lon: 108.26,
      opening_hours_status: "unverified", price_status: "unverified", star_rating_status: "unverified", source_urls: [], ticket_prices: [], verified_at: "2026-12-02",
      primary_image: currentImage
    }
  } as GuideEntryDetail;
}

it("uses the current guide primary photo as the hero instead of an older catalog photo", () => {
  const entry = imageEntry();
  render(<PoiDetailContent catalogPoi={{ ...entry.poi!, primary_image: oldCatalogImage }} entry={entry} language="vi" />);

  const hero = within(screen.getByTestId("poi-hero-image")).UNSAFE_getByType(Image);
  expect(hero.props.source).toEqual(expect.objectContaining({ uri: currentImage.image_url }));
  expect(screen.UNSAFE_getAllByType(Image)).toHaveLength(1);
  expect(screen.queryByText("Hình ảnh địa điểm")).toBeNull();
});

it("shows only one large primary photo even when the POI has multiple photos", () => {
  const entry = imageEntry();
  const secondary = { ...currentImage, image_url: "https://images.example/secondary.jpg" };
  entry.images = [secondary, currentImage];
  render(<PoiDetailContent catalogPoi={{ ...entry.poi!, primary_image: oldCatalogImage }} entry={entry} language="vi" />);

  const images = screen.UNSAFE_getAllByType(Image);
  expect(images.map((image) => image.props.source.uri)).toEqual([currentImage.image_url]);
  expect(screen.queryByText("Hình ảnh địa điểm")).toBeNull();
});

it("uses a guide gallery photo as the hero when the guide has no primary photo", () => {
  const entry = imageEntry();
  entry.poi!.primary_image = null;
  render(<PoiDetailContent catalogPoi={{ ...entry.poi!, primary_image: oldCatalogImage }} entry={entry} language="vi" />);

  expect(within(screen.getByTestId("poi-hero-image")).UNSAFE_getByType(Image).props.source.uri).toBe(currentImage.image_url);
});

it("uses the catalog primary photo when the guide has no photos", () => {
  const entry = imageEntry();
  entry.poi!.primary_image = null;
  entry.images = [];
  render(<PoiDetailContent catalogPoi={{ ...entry.poi!, primary_image: currentImage }} entry={entry} language="vi" />);

  expect(within(screen.getByTestId("poi-hero-image")).UNSAFE_getByType(Image).props.source.uri).toBe(currentImage.image_url);
});

it("keeps the category placeholder when neither source has a photo", () => {
  const entry = imageEntry();
  entry.poi!.primary_image = null;
  entry.images = [];
  render(<PoiDetailContent entry={entry} language="vi" />);

  expect(screen.getByTestId("poi-hero-image")).toBeTruthy();
  expect(screen.UNSAFE_queryAllByType(Image)).toHaveLength(0);
});
