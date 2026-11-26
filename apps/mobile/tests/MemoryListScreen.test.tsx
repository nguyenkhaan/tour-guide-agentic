import { useIsFocused } from "@react-navigation/native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";

import type { MemoryItem } from "../src/api/client/memoryApi";
import type { AuthApi, AuthTokens } from "../src/api/client/tourGuideApi";
import { AppButton } from "../src/components/AppButton";
import { AuthProvider, useAuth } from "../src/features/auth/AuthContext";
import { MemoryListScreen } from "../src/features/profile/screens/MemoryListScreen";

jest.mock("@react-navigation/native", () => ({
  ...jest.requireActual("@react-navigation/native"),
  useIsFocused: jest.fn(() => true)
}));

const authTokens: AuthTokens = {
  access_token: "synthetic-memory-access", refresh_token: "synthetic-memory-refresh", token_type: "bearer",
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
  const authApi: AuthApi = {
    getSession: jest.fn(), register: jest.fn(), login: jest.fn().mockResolvedValue(authTokens),
    refresh: jest.fn(), logout: jest.fn()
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

it("loads and paginates authenticated memories with scope, sensitivity and expiry", async () => {
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item], "sample-cursor"))
    .mockResolvedValueOnce(page([sensitive]));
  await mount();
  expect(await screen.findByText("Nhịp độ: Thư thả")).toBeTruthy();
  expect(screen.getByText("Mọi chuyến đi · Hết hạn 17/02/2099")).toBeTruthy();
  fireEvent.press(screen.getByRole("button", { name: "Xem thêm" }));
  expect(await screen.findByText("Nhạy cảm")).toBeTruthy();
  expect(screen.getByText("Đà Lạt · Hết hạn 17/02/2099")).toBeTruthy();
  expect(new URL((fetchSpy.mock.calls[1][0] as Request).url).searchParams.get("cursor")).toBe("sample-cursor");
  for (const [request] of fetchSpy.mock.calls) {
    expect((request as Request).headers.get("Authorization")).toBe("Bearer synthetic-memory-access");
  }
});

it("updates through the generated client and renders the server response", async () => {
  const updated = { ...item, value: { preferred_pace: "moderate", max_walking_km_per_day: 4 }, expires_at: "2099-02-20T00:00:00Z" };
  const fetchSpy = jest.spyOn(global, "fetch").mockResolvedValueOnce(page([item])).mockResolvedValueOnce(json(updated));
  await mount();
  await editPace();
  expect(await screen.findByText("Đã lưu thay đổi.")).toBeTruthy();
  expect(screen.getByText("Nhịp độ: Vừa phải")).toBeTruthy();
  expect(screen.getByText("Mọi chuyến đi · Hết hạn 20/02/2099")).toBeTruthy();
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
