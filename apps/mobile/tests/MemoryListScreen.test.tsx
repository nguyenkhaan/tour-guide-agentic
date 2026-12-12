import { useIsFocused } from "@react-navigation/native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";

import type { MemoryItem } from "../src/api/client/memoryApi";
import { createTourGuideApi, type AuthTokens } from "../src/api/client/tourGuideApi";
import { AppButton } from "../src/components/AppButton";
import { AuthProvider, useAuth } from "../src/features/auth/AuthContext";
import { MemoryListScreen } from "../src/features/profile/screens/MemoryListScreen";

jest.mock("@react-navigation/native", () => ({
  ...jest.requireActual("@react-navigation/native"),
  useIsFocused: jest.fn(() => true)
}));

const authTokens: AuthTokens = {
  access_token: ["synthetic", "memory", "access"].join("-"),
  refresh_token: ["synthetic", "memory", "refresh"].join("-"),
  token_type: "bearer",
  expires_at: "2099-01-01T00:00:00Z", email: "memory@example.invalid", display_name: "Khách",
  role: "user", status: "active"
};
const item: MemoryItem = {
  memory_id: "00000000-0000-4000-8000-000000000001", kind: "pace", scope: "global", sensitivity: "normal",
  destination_id: null, value: { preferred_pace: "relaxed", max_walking_km_per_day: 4 },
  source: "Sở thích tổng hợp", created_at: "2026-11-19T00:00:00Z", updated_at: "2026-11-19T00:00:00.123456Z",
  expires_at: "2099-02-17T00:00:00Z"
};
const sensitive: MemoryItem = {
  ...item, memory_id: "00000000-0000-4000-8000-000000000002", kind: "mobility", scope: "destination",
  destination_id: "da-lat", value: { note: "Lưu ý thử nghiệm", requires_step_free_access: true },
  sensitivity: "sensitive", consent_at: item.updated_at
};

function json(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json" } });
}

function page(items: MemoryItem[], nextCursor: string | null = null) {
  return json({ items, has_more: Boolean(nextCursor), next_cursor: nextCursor });
}

function App() {
  const auth = useAuth();
  return auth.identity
    ? <MemoryListScreen navigation={{ goBack: jest.fn() } as never} route={{ key: "memory", name: "MemoryList" }} />
    : <AppButton label="Sign in test" onPress={() => void auth.login({ email: authTokens.email, password: "synthetic-password" })} />;
}

async function mount() {
  const authApi = {
    ...createTourGuideApi(),
    getSession: jest.fn(), register: jest.fn(), login: jest.fn().mockResolvedValue(authTokens),
    refresh: jest.fn(), logout: jest.fn(), getProfile: jest.fn().mockResolvedValue({ locale: "vi" })
  };
  const view = () => <AuthProvider api={authApi}><App /></AuthProvider>;
  const result = render(view());
  fireEvent.press(screen.getByText("Sign in test"));
  await waitFor(() => expect(screen.getByTestId("memory-list-screen")).toBeTruthy());
  return { ...result, view };
}

async function editPace() {
  fireEvent.press(await screen.findByText("Nhịp độ: Thư thả"));
  fireEvent.press(screen.getByRole("button", { name: "Sửa" }));
  fireEvent.press(screen.getByRole("button", { name: "Vừa phải" }));
  fireEvent.press(screen.getByRole("button", { name: "Lưu thay đổi" }));
}

afterEach(() => {
  jest.restoreAllMocks();
  jest.mocked(useIsFocused).mockReturnValue(true);
});

async function openCreate(kind: string) {
  fireEvent.press(await screen.findByRole("button", { name: "Thêm sở thích" }));
  const form = within(screen.getByTestId("memory-create-form"));
  fireEvent.press(form.getByRole("button", { name: kind }));
  return form;
}

it("creates a typed memory, retries the same payload with the same key and displays backend data", async () => {
  const created: MemoryItem = { ...item, kind: "food_preference", value: { preference: "like", cuisine_or_dish: "Ăn chay" } };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([]))
    .mockResolvedValueOnce(json({ detail: "Not available" }, 503)).mockResolvedValueOnce(json(created, 201));
  await mount();
  const form = await openCreate("Ăn uống");
  expect(form.getByRole("button", { name: "Lưu sở thích" })).toBeDisabled();
  fireEvent.changeText(form.getByLabelText("Món ăn hoặc loại ẩm thực"), "  Ăn chay  ");
  fireEvent.press(form.getByRole("button", { name: "Lưu sở thích" }));
  expect(await form.findByText("Không thể kết nối máy chủ. Hãy thử lại.")).toBeTruthy();
  fireEvent.press(form.getByRole("button", { name: "Lưu sở thích" }));
  expect(await screen.findByText("Thích Ăn chay")).toBeTruthy();
  const first = fetchSpy.mock.calls[1][0] as Request;
  const retry = fetchSpy.mock.calls[2][0] as Request;
  expect(first.method).toBe("POST");
  expect(new URL(first.url).pathname).toBe("/api/memory");
  expect(first.headers.get("Authorization")).toBe(`Bearer ${authTokens.access_token}`);
  expect(first.headers.get("Idempotency-Key")).toMatch(/^memory-create-/);
  expect(retry.headers.get("Idempotency-Key")).toBe(first.headers.get("Idempotency-Key"));
  await expect(retry.json()).resolves.toEqual({
    kind: "food_preference", scope: "global", destination_id: null, sensitivity: "normal",
    value: { preference: "like", cuisine_or_dish: "Ăn chay", note: null },
    source: "Người dùng tự thêm trong Hồ sơ.", consent_to_sensitive_storage: false
  });
});

it("requires separate consent before creating a sensitive memory", async () => {
  const created: MemoryItem = { ...item, kind: "dietary_allergy", sensitivity: "sensitive", consent_at: item.updated_at,
    value: { item: "Đậu phộng", label_vi: "Đậu phộng" } };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([])).mockResolvedValueOnce(json(created, 201));
  await mount();
  const form = await openCreate("Dị ứng");
  expect(form.queryByRole("button", { name: "Thông thường" })).toBeNull();
  fireEvent.changeText(form.getByLabelText("Tác nhân dị ứng"), "Đậu phộng");
  fireEvent.changeText(form.getByLabelText("Tên hiển thị"), "Đậu phộng");
  fireEvent.press(form.getByRole("button", { name: "Lưu sở thích" }));
  fireEvent.press(within(screen.getByTestId("memory-create-consent")).getByText("Không lưu"));
  expect(fetchSpy).toHaveBeenCalledTimes(1);
  fireEvent.press(form.getByRole("button", { name: "Lưu sở thích" }));
  fireEvent.press(within(screen.getByTestId("memory-create-consent")).getByText("Đồng ý lưu"));
  expect(await screen.findByText("Dị ứng: Đậu phộng")).toBeTruthy();
  await expect((fetchSpy.mock.calls[1][0] as Request).json()).resolves.toMatchObject({
    kind: "dietary_allergy", sensitivity: "sensitive", consent_to_sensitive_storage: true
  });
});

it("takes visited POIs from the selected catalog and clears the POI when destination changes", async () => {
  const created: MemoryItem = { ...item, kind: "visited_poi", scope: "destination", destination_id: "nha-trang",
    value: { poi_id: "nha-trang:poi:001", visited_date: "2026-01-01" } };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([]))
    .mockResolvedValueOnce(json({ items: [
      { destination_id: "da-lat", name_vi: "Đà Lạt" }, { destination_id: "nha-trang", name_vi: "Nha Trang" }
    ] }))
    .mockResolvedValueOnce(json({ destination_id: "da-lat", items: [
      { destination_id: "da-lat", poi_id: "da-lat:poi:001", name_vi: "Điểm Đà Lạt", name_en: "Da Lat POI" },
      { destination_id: "nha-trang", poi_id: "nha-trang:poi:002", name_vi: "Sai điểm đến", name_en: "Wrong POI" }
    ] }))
    .mockResolvedValueOnce(json({ destination_id: "nha-trang", items: [
      { destination_id: "nha-trang", poi_id: "nha-trang:poi:001", name_vi: "Điểm Nha Trang", name_en: "Nha Trang POI" }
    ] }))
    .mockResolvedValueOnce(json(created, 201));
  await mount();
  const form = await openCreate("Địa điểm đã ghé");
  expect(form.queryByRole("button", { name: "Mọi chuyến đi" })).toBeNull();
  fireEvent.press(await form.findByRole("button", { name: "Đà Lạt" }));
  fireEvent.press(await form.findByRole("button", { name: "Điểm Đà Lạt" }));
  expect(form.queryByText("Sai điểm đến")).toBeNull();
  fireEvent.changeText(form.getByLabelText("Ngày đã ghé (YYYY-MM-DD)"), "2026-01-01");
  fireEvent.press(form.getByRole("button", { name: "Nha Trang" }));
  const newPoi = await form.findByRole("button", { name: "Điểm Nha Trang" });
  expect(form.getByRole("button", { name: "Lưu sở thích" })).toBeDisabled();
  fireEvent.press(newPoi);
  fireEvent.changeText(form.getByLabelText("Ngày đã ghé (YYYY-MM-DD)"), "2099-01-01");
  expect(form.getByRole("button", { name: "Lưu sở thích" })).toBeDisabled();
  fireEvent.changeText(form.getByLabelText("Ngày đã ghé (YYYY-MM-DD)"), "2026-01-01");
  fireEvent.press(form.getByRole("button", { name: "Lưu sở thích" }));
  expect(await screen.findByText("Đã ghé địa điểm · 01/01/2026")).toBeTruthy();
  expect(new URL((fetchSpy.mock.calls[2][0] as Request).url).pathname).toBe("/api/destinations/da-lat/pois");
  expect(new URL((fetchSpy.mock.calls[3][0] as Request).url).pathname).toBe("/api/destinations/nha-trang/pois");
  await expect((fetchSpy.mock.calls[4][0] as Request).json()).resolves.toMatchObject({
    kind: "visited_poi", scope: "destination", destination_id: "nha-trang",
    value: { poi_id: "nha-trang:poi:001", visited_date: "2026-01-01" }
  });
});

it("refreshes the list and offers editing the existing item after a create conflict", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item]))
    .mockResolvedValueOnce(json({ detail: "Raw conflict" }, 409)).mockResolvedValueOnce(page([item]));
  await mount();
  const form = await openCreate("Nhịp độ");
  fireEvent.press(form.getByRole("button", { name: "Dày lịch" }));
  fireEvent.press(form.getByRole("button", { name: "Lưu sở thích" }));
  expect(await screen.findByText(/Sở thích mới mâu thuẫn/)).toBeTruthy();
  fireEvent.press(await screen.findByText("Nhịp độ: Thư thả"));
  expect(screen.getByRole("button", { name: "Sửa" })).toBeEnabled();
  expect(screen.queryByText("Raw conflict")).toBeNull();
  expect(fetchSpy.mock.calls.map(([request]) => (request as Request).method)).toEqual(["GET", "POST", "GET"]);
});

it("renders a single row if the create API returns an existing identical memory", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item]))
    .mockResolvedValueOnce(json(item, 201));
  await mount();
  const form = await openCreate("Nhịp độ");
  fireEvent.press(form.getByRole("button", { name: "Thư thả" }));
  fireEvent.press(form.getByRole("button", { name: "Lưu sở thích" }));
  expect(await screen.findByText("Đã lưu sở thích.")).toBeTruthy();
  expect(screen.getAllByTestId("memory-" + item.memory_id)).toHaveLength(1);
  expect(fetchSpy).toHaveBeenCalledTimes(2);
});

it("loads and paginates authenticated memories with scope, sensitivity and expiry", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item], "sample-cursor"))
    .mockResolvedValueOnce(page([sensitive]));
  await mount();
  expect(await screen.findByText("Nhịp độ: Thư thả")).toBeTruthy();
  expect(screen.getByText("Mọi chuyến đi · hết hạn 17/02/2099")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Xem thêm" }));
  expect(await screen.findByText(/nhạy cảm$/)).toBeTruthy();
  expect(screen.getByText("Đà Lạt · nhạy cảm · đã đồng ý lưu · hết hạn 17/02/2099")).toBeTruthy();
  expect(new URL((fetchSpy.mock.calls[1][0] as Request).url).searchParams.get("cursor")).toBe("sample-cursor");
  for (const [request] of fetchSpy.mock.calls) {
    expect((request as Request).headers.get("Authorization")).toBe(`Bearer ${authTokens.access_token}`);
  }
});

it("updates through the generated client and renders the server response", async () => {
  const updated = { ...item, value: { preferred_pace: "moderate", max_walking_km_per_day: 4 }, expires_at: "2099-02-20T00:00:00Z" };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item])).mockResolvedValueOnce(json(updated));
  await mount();
  await editPace();
  expect(await screen.findByText("Đã lưu thay đổi.")).toBeTruthy();
  expect(screen.getByText("Nhịp độ: Vừa phải")).toBeTruthy();
  expect(screen.getByText("Mọi chuyến đi · hết hạn 20/02/2099")).toBeTruthy();
  const request = fetchSpy.mock.calls[1][0] as Request;
  expect(request.method).toBe("PUT");
  expect(new URL(request.url).pathname).toBe("/api/memory/" + item.memory_id);
  expect(request.headers.get("Idempotency-Key")).toMatch(/^memory-edit-/);
  await expect(request.json()).resolves.toEqual({
    kind: "pace", scope: "global", destination_id: null, sensitivity: "normal", value: updated.value,
    source: "Người dùng chỉnh sửa trong Hồ sơ.", expected_updated_at: item.updated_at,
    consent_to_sensitive_storage: false
  });
});

it("reloads the list after conflict and leaves the next edit up to the user", async () => {
  const latest: MemoryItem = { ...item, value: { preferred_pace: "packed" }, updated_at: "2026-11-20T00:00:00Z" };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item]))
    .mockResolvedValueOnce(json({ detail: "Private conflict detail" }, 409)).mockResolvedValueOnce(page([latest]));
  await mount();
  await editPace();
  expect(await screen.findByText("Nhịp độ: Dày lịch")).toBeTruthy();
  expect(screen.getByText(/Không thể lưu do xung đột/)).toBeTruthy();
  expect(screen.queryByText(/Private conflict detail/)).toBeNull();
  expect(fetchSpy.mock.calls.map(([request]) => (request as Request).method)).toEqual(["GET", "PUT", "GET"]);
});

it("keeps the existing item when consent is refused and sends consent only after confirmation", async () => {
  const updated = { ...sensitive, value: { note: "Lưu ý đã sửa", requires_step_free_access: true } };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([sensitive])).mockResolvedValueOnce(json(updated));
  await mount();
  fireEvent.press(await screen.findByText("Lưu ý thử nghiệm"));
  fireEvent.press(screen.getByRole("button", { name: "Sửa" }));
  fireEvent.changeText(screen.getByLabelText("Nội dung ghi chú"), "Lưu ý đã sửa");
  fireEvent.press(screen.getByRole("button", { name: "Lưu thay đổi" }));
  fireEvent.press(within(screen.getByTestId("memory-consent")).getByText("Không lưu"));
  expect(fetchSpy).toHaveBeenCalledTimes(1);
  expect(screen.getByText("Lưu ý thử nghiệm")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Lưu thay đổi" }));
  fireEvent.press(within(screen.getByTestId("memory-consent")).getByText("Đồng ý lưu"));
  expect(await screen.findByText("Đã lưu thay đổi.")).toBeTruthy();
  await expect((fetchSpy.mock.calls[1][0] as Request).json()).resolves.toMatchObject({
    sensitivity: "sensitive", expected_updated_at: sensitive.updated_at, consent_to_sensitive_storage: true
  });
});

it("deletes only after confirmation and shows the empty state after a 204", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item]))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  await mount();
  fireEvent.press(await screen.findByText("Nhịp độ: Thư thả"));
  fireEvent.press(screen.getByRole("button", { name: "Xóa" }));
  expect(fetchSpy).toHaveBeenCalledTimes(1);
  fireEvent.press(within(screen.getByTestId("memory-delete-confirm")).getByRole("button", { name: "Xóa" }));
  expect(await screen.findByText("Chưa ghi nhớ sở thích nào")).toBeTruthy();
  const request = fetchSpy.mock.calls[1][0] as Request;
  expect(request.method).toBe("DELETE");
  expect(new URL(request.url).pathname).toBe("/api/memory/" + item.memory_id);
});

it("shows a safe error and retries loading when the service is unavailable", async () => {
  jest.spyOn(global, "fetch").mockResolvedValueOnce(json({ detail: "Private unavailable detail" }, 503))
    .mockResolvedValueOnce(page([]));
  await mount();
  expect(await screen.findByText("Không thể kết nối máy chủ. Hãy thử lại.")).toBeTruthy();
  expect(screen.queryByText(/Private unavailable detail/)).toBeNull();
  fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
  expect(await screen.findByText("Chưa ghi nhớ sở thích nào")).toBeTruthy();
});

it("refreshes the list when the selected item is no longer available at delete time", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item]))
    .mockResolvedValueOnce(json({ detail: "Memory not found" }, 404)).mockResolvedValueOnce(page([]));
  await mount();
  fireEvent.press(await screen.findByText("Nhịp độ: Thư thả"));
  fireEvent.press(screen.getByRole("button", { name: "Xóa" }));
  fireEvent.press(within(screen.getByTestId("memory-delete-confirm")).getByRole("button", { name: "Xóa" }));
  expect(await screen.findByText("Chưa ghi nhớ sở thích nào")).toBeTruthy();
  expect(screen.getByText("Sở thích đã hết hạn hoặc không còn khả dụng.")).toBeTruthy();
  expect(fetchSpy.mock.calls.map(([request]) => (request as Request).method)).toEqual(["GET", "DELETE", "GET"]);
});

it("clears private rows when the screen loses focus and reloads on return", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([sensitive])).mockResolvedValueOnce(page([]));
  const { rerender, view } = await mount();
  expect(await screen.findByText("Lưu ý thử nghiệm")).toBeTruthy();
  jest.mocked(useIsFocused).mockReturnValue(false);
  rerender(view());
  expect(screen.queryByText("Lưu ý thử nghiệm")).toBeNull();
  jest.mocked(useIsFocused).mockReturnValue(true);
  rerender(view());
  expect(await screen.findByText("Chưa ghi nhớ sở thích nào")).toBeTruthy();
  expect(fetchSpy).toHaveBeenCalledTimes(2);
});

it("opens the typed form ready to fill, keeps described text and carries it when switching kinds", async () => {
  jest.spyOn(global, "fetch").mockResolvedValueOnce(page([]));
  await mount();
  fireEvent.press(await screen.findByRole("button", { name: "Thêm sở thích" }));
  const form = within(screen.getByTestId("memory-create-form"));
  // One step: food fields are shown immediately; the describe-in-words path is collapsed.
  expect(form.getByLabelText("Món ăn hoặc loại ẩm thực")).toBeTruthy();
  expect(form.queryByLabelText("Sở thích mới")).toBeNull();
  fireEvent.press(form.getByText("Hoặc mô tả bằng lời để trợ lý gợi ý"));
  fireEvent.changeText(form.getByLabelText("Sở thích mới"), "Thích đi dạo hồ buổi sáng");

  fireEvent.press(form.getByRole("button", { name: "Ghi chú chung" }));
  expect(form.getByLabelText("Nội dung ghi chú").props.value).toBe("Thích đi dạo hồ buổi sáng");
  expect(form.getByRole("button", { name: "Lưu sở thích" })).not.toBeDisabled();

  fireEvent.changeText(form.getByLabelText("Nội dung ghi chú"), "Đi dạo hồ Xuân Hương lúc 6 giờ");
  fireEvent.press(form.getByRole("button", { name: "Ăn uống" }));
  expect(form.getByLabelText("Ghi chú (không bắt buộc)").props.value).toBe("Đi dạo hồ Xuân Hương lúc 6 giờ");

  // A kind without a note field (pace) does not erase the original description.
  fireEvent.press(form.getByRole("button", { name: "Nhịp độ" }));
  fireEvent.press(form.getByRole("button", { name: "Ghi chú chung" }));
  expect(form.getByLabelText("Nội dung ghi chú").props.value).toBe("Thích đi dạo hồ buổi sáng");
});

it("explains an invalid walking limit, strips units and sends a comma decimal as a number", async () => {
  const created: MemoryItem = { ...item, value: { preferred_pace: "relaxed", max_walking_km_per_day: 2.5 } };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([])).mockResolvedValueOnce(json(created, 201));
  await mount();
  const form = await openCreate("Nhịp độ");
  fireEvent.press(form.getByRole("button", { name: "Thư thả" }));
  const km = form.getByLabelText("Đi bộ tối đa mỗi ngày (km)");

  fireEvent.changeText(km, "0");
  expect(form.getByText("Nhập số km lớn hơn 0, ví dụ 3 hoặc 2,5.")).toBeTruthy();
  expect(form.getByRole("button", { name: "Lưu sở thích" })).toBeDisabled();

  fireEvent.changeText(km, "3 km");
  expect(km.props.value).toBe("3");
  expect(form.queryByText("Nhập số km lớn hơn 0, ví dụ 3 hoặc 2,5.")).toBeNull();

  fireEvent.changeText(km, "2,5");
  fireEvent.press(form.getByRole("button", { name: "Lưu sở thích" }));
  await screen.findByText("Đã lưu sở thích.");
  await expect((fetchSpy.mock.calls[1][0] as Request).json()).resolves.toMatchObject({
    kind: "pace", value: { preferred_pace: "relaxed", max_walking_km_per_day: 2.5 }
  });
});
