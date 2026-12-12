import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { TourGuideApi, UserProfile } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ProfileScreen } from "../src/features/profile/screens/ProfileScreen";

const profile: UserProfile = {
  display_name: "Khách",
  preferences_json: { food: true },
  default_budget_vnd: 2_000_000,
  locale: "vi",
  created_at: "2026-11-12T00:00:00Z",
  updated_at: "2026-11-12T00:00:00Z"
};

function createApi(overrides: Partial<jest.Mocked<TourGuideApi>> = {}): jest.Mocked<TourGuideApi> {
  return {
    getLiveness: jest.fn(),
    getSession: jest.fn(),
    register: jest.fn(),
    login: jest.fn(),
    refresh: jest.fn(),
    logout: jest.fn(),
    getProfile: jest.fn().mockResolvedValue(profile),
    updateProfile: jest.fn().mockResolvedValue(profile),
    listAgentSessions: jest.fn(),
    createAgentSession: jest.fn(),
    updateAgentSession: jest.fn(),
    listSessionMessages: jest.fn(),
    createSessionMessage: jest.fn(),
    ...overrides
  } as jest.Mocked<TourGuideApi>;
}

function renderProfile(api: jest.Mocked<TourGuideApi>) {
  return render(
    <AuthProvider api={api}>
      <ProfileScreen navigation={{ navigate: jest.fn() } as never} route={{ key: "profile", name: "Profile" } as never} />
    </AuthProvider>
  );
}

describe("ProfileScreen", () => {
  it("loads profile fields into the personal-information editor and submits their generated DTO", async () => {
    const updatedProfile = { ...profile, display_name: "Linh", preferences_json: { food: [true, "phở"] }, default_budget_vnd: 3_000_000 };
    const api = createApi({ updateProfile: jest.fn().mockResolvedValue(updatedProfile) });
    renderProfile(api);

    await waitFor(() => expect(screen.getByText("Khách")).toBeTruthy());
    fireEvent.press(screen.getByRole("button", { name: "Thông tin cá nhân" }));

    expect(screen.getByLabelText("Ngân sách mặc định (VND)").props.value).toBe("2000000");
    expect(screen.queryByLabelText("Ngôn ngữ")).toBeNull();
    expect(screen.queryByLabelText("Địa chỉ")).toBeNull();
    fireEvent.changeText(screen.getByLabelText("Tên hiển thị"), "Linh");
    fireEvent.changeText(screen.getByLabelText("Ngân sách mặc định (VND)"), "3000000");
    fireEvent.press(screen.getByRole("button", { name: "Thêm giá trị cho Ẩm thực" }));
    fireEvent.changeText(screen.getByLabelText("Thêm giá trị cho Ẩm thực"), "phở");
    fireEvent(screen.getByLabelText("Thêm giá trị cho Ẩm thực"), "endEditing", { nativeEvent: { text: "phở" } });
    fireEvent.press(screen.getByText("Lưu thay đổi"));

    await waitFor(() => expect(api.updateProfile).toHaveBeenCalledWith({ display_name: "Linh", preferences_json: { food: [true, "phở"] }, default_budget_vnd: 3_000_000 }));
  });

  it("opens language separately and saves only the selected locale", async () => {
    const api = createApi({ updateProfile: jest.fn().mockResolvedValueOnce({ ...profile, locale: "en" }).mockResolvedValueOnce(profile) });
    renderProfile(api);
    // Inline VI/EN segmented control saves immediately (no language modal).
    expect(await screen.findByLabelText("Ngôn ngữ hiện tại: Tiếng Việt")).toBeTruthy();
    fireEvent.press(screen.getByTestId("profile-language-vi"));
    expect(api.updateProfile).not.toHaveBeenCalled();
    fireEvent.press(screen.getByTestId("profile-language-en"));
    expect(screen.queryByLabelText("Tên hiển thị")).toBeNull();
    await waitFor(() => expect(api.updateProfile).toHaveBeenCalledWith({ locale: "en" }));
    expect(await screen.findByLabelText("Current language: English")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Chats" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Personal information" })).toBeTruthy();
    fireEvent.press(screen.getByTestId("profile-language-vi"));
    await waitFor(() => expect(api.updateProfile).toHaveBeenLastCalledWith({ locale: "vi" }));
    expect(await screen.findByRole("tab", { name: "Hội thoại" })).toBeTruthy();
  });

  it("keeps Vietnamese and the selection dialog open when saving fails", async () => {
    const api = createApi({ updateProfile: jest.fn().mockRejectedValue(new Error("offline")) });
    renderProfile(api);
    fireEvent.press(await screen.findByTestId("profile-language-en"));
    expect(await screen.findByText("Không thể lưu ngôn ngữ. Hãy thử lại.")).toBeTruthy();
    expect(screen.getByLabelText("Ngôn ngữ hiện tại: Tiếng Việt")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Hội thoại" })).toBeTruthy();
  });

  it("rejects a negative or fractional budget without calling the API", async () => {
    const api = createApi();
    renderProfile(api);
    await waitFor(() => expect(screen.getByText("Khách")).toBeTruthy());
    fireEvent.press(screen.getByRole("button", { name: "Sửa thông tin cá nhân" }));
    for (const value of ["-1", "1.5"]) {
      fireEvent.changeText(screen.getByLabelText("Ngân sách mặc định (VND)"), value);
      fireEvent.press(screen.getByText("Lưu thay đổi"));
      expect(await screen.findByText("Ngân sách cần là số nguyên không âm.")).toBeTruthy();
    }
    expect(api.updateProfile).not.toHaveBeenCalled();
  });

  it("keeps the static profile shell visible while the profile is still loading", async () => {
    const api = createApi({ getProfile: jest.fn(() => new Promise<UserProfile>(() => undefined)) });
    renderProfile(api);
    // Menu rows and sign-out render before the backend answers…
    expect(await screen.findByText("Sở thích đã ghi nhớ")).toBeTruthy();
    expect(screen.getByText("Quyền riêng tư")).toBeTruthy();
    expect(screen.getByText("Đăng xuất")).toBeTruthy();
    expect(screen.queryByText("Đang tải hồ sơ…")).toBeNull();
    // …while data-bound parts wait: budget caption, stats skeleton, disabled edit and language.
    expect(screen.getByText("Đang tải…")).toBeTruthy();
    expect(screen.getAllByLabelText("Đang tải").length).toBe(3);
    expect(screen.getByRole("button", { name: "Sửa thông tin cá nhân" })).toBeDisabled();
    fireEvent.press(screen.getByTestId("profile-language-en"));
    expect(api.updateProfile).not.toHaveBeenCalled();
  });

  it("omits a group without values when saving", async () => {
    const api = createApi();
    renderProfile(api);

    await waitFor(() => expect(screen.getByText("Khách")).toBeTruthy());
    fireEvent.press(screen.getByRole("button", { name: "Thông tin cá nhân" }));
    fireEvent.press(screen.getByLabelText("Thêm nhóm sở thích"));
    fireEvent.changeText(screen.getByLabelText("Tên nhóm sở thích"), "empty");
    fireEvent(screen.getByLabelText("Tên nhóm sở thích"), "endEditing", { nativeEvent: { text: "empty" } });
    fireEvent.press(screen.getByText("Lưu thay đổi"));

    await waitFor(() => expect(api.updateProfile).toHaveBeenCalledWith(expect.objectContaining({ preferences_json: { food: true } })));
  });

  it("makes the supported and demo capability map discoverable without exposing booking", async () => {
    const api = createApi();
    renderProfile(api);

    await waitFor(() => expect(screen.getByText("Tính năng đang thử")).toBeTruthy());
    expect(screen.getByText("Demo")).toBeTruthy();
    fireEvent.press(screen.getByRole("button", { name: "Tính năng đang thử" }));

    expect(screen.getByText("Chatbot đồng hành chuyến đi")).toBeTruthy();
    expect(screen.getAllByLabelText("Dữ liệu minh hoạ, chưa kết nối máy chủ").length).toBeGreaterThan(0);
    expect(screen.queryByText("Đặt chỗ giả lập")).toBeNull();
  });
});
