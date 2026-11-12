import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";

import type { TourGuideApi, UserProfile } from "../src/api/client/tourGuideApi";
import { AuthProvider } from "../src/features/auth/AuthContext";
import { ProfileScreen } from "../src/features/profile/ProfileScreen";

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
    const updatedProfile = { ...profile, display_name: "Linh", preferences_json: { food: false, pace: "slow" }, default_budget_vnd: 3_000_000 };
    const api = createApi({ updateProfile: jest.fn().mockResolvedValue(updatedProfile) });
    renderProfile(api);

    await waitFor(() => expect(screen.getByText("Khách")).toBeTruthy());
    fireEvent.press(screen.getByRole("button", { name: "Thông tin cá nhân" }));

    expect(screen.getByLabelText("Ngân sách mặc định (VND)").props.value).toBe("2000000");
    expect(screen.getByLabelText("Ngôn ngữ").props.value).toBe("vi");
    fireEvent.changeText(screen.getByLabelText("Tên hiển thị"), "Linh");
    fireEvent.changeText(screen.getByLabelText("Ngân sách mặc định (VND)"), "3000000");
    fireEvent.changeText(screen.getByLabelText("Sở thích (JSON)"), '{"food": false, "pace": "slow"}');
    fireEvent.press(screen.getByText("Lưu thay đổi"));

    await waitFor(() => expect(api.updateProfile).toHaveBeenCalledWith({ display_name: "Linh", preferences_json: { food: false, pace: "slow" }, default_budget_vnd: 3_000_000, locale: "vi" }));
  });

  it("does not submit an invalid preferences JSON value", async () => {
    const api = createApi();
    renderProfile(api);

    await waitFor(() => expect(screen.getByText("Khách")).toBeTruthy());
    fireEvent.press(screen.getByRole("button", { name: "Thông tin cá nhân" }));
    fireEvent.changeText(screen.getByLabelText("Sở thích (JSON)"), "not-json");
    fireEvent.press(screen.getByText("Lưu thay đổi"));

    expect(screen.getByText("Sở thích chưa phải JSON hợp lệ.")).toBeTruthy();
    expect(api.updateProfile).not.toHaveBeenCalled();
  });
});
