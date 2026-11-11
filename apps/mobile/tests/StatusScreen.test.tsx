import { render, screen, waitFor } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import { getApiBaseUrl } from "../src/config/environment";
import { StatusScreen } from "../src/features/status/StatusScreen";
import React from "react";

const healthyApi = {
  getLiveness: jest.fn().mockResolvedValue({ status: "ok", message: "Cloudian 💙 Cloud" }),
  getSession: jest.fn().mockResolvedValue({ user_id: "local-test-user" })
};

describe("getApiBaseUrl", () => {
  it("allows private LAN IPv4 addresses over HTTP for physical device development", () => {
    expect(getApiBaseUrl("http://192.168.100.107:4000/")).toBe("http://192.168.100.107:4000");
  });

  it("rejects non-local HTTP hosts", () => {
    expect(() => getApiBaseUrl("http://example.com:4000")).toThrow(
      "EXPO_PUBLIC_API_BASE_URL must use HTTPS outside local development"
    );
  });
});

describe("StatusScreen", () => {
  it("shows loading before either health request has settled", () => {
    const never = new Promise<never>(() => undefined);

    render(<StatusScreen api={{ getLiveness: () => never, getSession: () => never }} />);

    expect(screen.getByText("Đang kiểm tra kết nối…")).toBeTruthy();
  });

  it("shows ready after liveness and authenticated session succeed", async () => {
    render(<StatusScreen api={healthyApi} />);

    await waitFor(() => expect(screen.getByText("Dịch vụ đã sẵn sàng")).toBeTruthy());
    expect(screen.getByText("Đã xác thực: local-test-user")).toBeTruthy();
  });

  it("shows unauthorized when the real auth boundary rejects the token", async () => {
    render(
      <StatusScreen
        api={{
          getLiveness: async () => ({ status: "ok", message: "Cloudian 💙 Cloud" }),
          getSession: async () => {
            throw new ApiClientError("unauthorized", "Authentication required", 401);
          }
        }}
      />
    );

    await waitFor(() => expect(screen.getByText("Cần đăng nhập")).toBeTruthy());
  });

  it("shows unavailable when the server cannot be reached", async () => {
    render(
      <StatusScreen
        api={{
          getLiveness: async () => {
            throw new ApiClientError("unavailable", "Không thể kết nối máy chủ");
          },
          getSession: healthyApi.getSession
        }}
      />
    );

    await waitFor(() => expect(screen.getByText("Dịch vụ tạm thời không khả dụng")).toBeTruthy());
  });

  it("shows the API detail for server errors", async () => {
    render(
      <StatusScreen
        api={{
          getLiveness: async () => {
            throw new ApiClientError("server", "Bảo trì theo kế hoạch", 500);
          },
          getSession: healthyApi.getSession
        }}
      />
    );

    await waitFor(() => expect(screen.getByText("Bảo trì theo kế hoạch")).toBeTruthy());
  });
});
