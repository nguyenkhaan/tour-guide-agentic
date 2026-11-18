import type { GuideEntryDetail, GuideLanguage } from "../../api/client/tourGuideApi";
import { normalizeSearch, type GuideCardItem } from "./guideCatalog";

/**
 * Labeled demo content for the guide when neither the guide API nor the POI catalog responds.
 * Shown only with a DemoBanner; never sent to the backend. No coordinates, prices or hours:
 * facts stay "Chưa xác minh".
 */
type DemoGuideEntry = { docId: string; destinationId: string; category: string; title: string; summary: string; sections: Array<{ heading: string; content: string }> };

const DEMO_ENTRIES: DemoGuideEntry[] = [
  {
    docId: "demo:da-lat:datanla",
    destinationId: "da-lat",
    category: "sightseeing",
    title: "Thác Datanla",
    summary: "Thác nước giữa rừng thông, phù hợp đi bộ ngắn và ngắm cảnh.",
    sections: [{ heading: "Điểm nổi bật", content: "Nội dung minh hoạ: thác nằm giữa rừng thông, có lối đi bộ xuống chân thác." }]
  },
  {
    docId: "demo:da-lat:cho-da-lat",
    destinationId: "da-lat",
    category: "sightseeing",
    title: "Chợ Đà Lạt",
    summary: "Khu chợ trung tâm với rau, hoa, đặc sản và đồ len.",
    sections: [{ heading: "Trải nghiệm", content: "Nội dung minh hoạ: dạo chợ buổi tối, thử món ăn đường phố và mua đặc sản." }]
  },
  {
    docId: "demo:nha-trang:ponagar",
    destinationId: "nha-trang",
    category: "sightseeing",
    title: "Tháp Bà Ponagar",
    summary: "Quần thể tháp Chăm cổ bên sông Cái.",
    sections: [{ heading: "Lịch sử", content: "Nội dung minh hoạ: công trình kiến trúc Chăm Pa, nơi thờ nữ thần Thiên Y A Na." }]
  },
  {
    docId: "demo:nha-trang:vien-hai-duong-hoc",
    destinationId: "nha-trang",
    category: "sightseeing",
    title: "Viện Hải dương học",
    summary: "Bảo tàng sinh vật biển và các bể trưng bày.",
    sections: [{ heading: "Điểm nổi bật", content: "Nội dung minh hoạ: khu trưng bày mẫu vật và bể nuôi sinh vật biển." }]
  }
];

export const DEMO_GUIDE_CARDS: GuideCardItem[] = DEMO_ENTRIES.map((entry) => ({
  key: entry.docId,
  destinationId: entry.destinationId,
  docId: entry.docId,
  title: entry.title,
  excerpt: entry.summary,
  category: entry.category,
  image: null,
  languages: ["vi"],
  sourceLicense: null,
  searchText: normalizeSearch(`${entry.title} ${entry.summary}`)
}));

export function demoGuideDetail(docId: string, language: GuideLanguage): { entry: GuideEntryDetail; category: string } | null {
  const demo = DEMO_ENTRIES.find((item) => item.docId === docId);
  if (!demo) return null;
  return {
    category: demo.category,
    entry: {
      available_languages: ["vi"],
      destination_id: demo.destinationId,
      doc_id: demo.docId,
      images: [],
      kind: "poi",
      language,
      poi: null,
      poi_id: null,
      sections: demo.sections,
      sources: [],
      title: demo.title
    }
  };
}
