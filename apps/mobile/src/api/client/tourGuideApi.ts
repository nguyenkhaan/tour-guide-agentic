import createClient from "openapi-fetch";

import type { components, paths } from "../generated/schema";
import { createConfiguredFetch, throwForApiError, type HttpClientOptions } from "./http";

export type Liveness = components["schemas"]["LivenessResponse"];
export type Session = components["schemas"]["SessionResponse"];
export type RegisterRequest = components["schemas"]["RegisterRequest"];
export type LoginRequest = components["schemas"]["LoginRequest"];
export type LogoutRequest = components["schemas"]["LogoutRequest"];
export type AuthTokens = components["schemas"]["AuthTokenResponse"];
export type RefreshedAccessToken = components["schemas"]["AccessTokenResponse"];

export type TourGuideApi = {
  getLiveness(): Promise<Liveness>;
  getSession(): Promise<Session>;
  register(body: RegisterRequest): Promise<AuthTokens>;
  login(body: LoginRequest): Promise<AuthTokens>;
  refresh(refreshToken: string): Promise<RefreshedAccessToken>;
  logout(refreshToken: string): Promise<void>;
};

export type StatusApi = Pick<TourGuideApi, "getLiveness" | "getSession">;
export type AuthApi = Pick<TourGuideApi, "getSession" | "register" | "login" | "refresh" | "logout">;

export function createTourGuideApi(options: HttpClientOptions = {}): TourGuideApi {
  const transport = createConfiguredFetch(options);
  const client = createClient<paths>({ baseUrl: transport.baseUrl, fetch: transport.fetch });

  return {
    async getLiveness(): Promise<Liveness> {
      const response = await client.GET("/api/health/liveness");
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as Liveness;
    },
    async getSession(): Promise<Session> {
      const response = await client.GET("/api/auth/session");
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as Session;
    },
    async register(body: RegisterRequest): Promise<AuthTokens> {
      const response = await client.POST("/api/auth/register", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AuthTokens;
    },
    async login(body: LoginRequest): Promise<AuthTokens> {
      const response = await client.POST("/api/auth/login", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AuthTokens;
    },
    async refresh(refreshToken: string): Promise<RefreshedAccessToken> {
      const response = await client.POST("/api/auth/refresh", { body: { refresh_token: refreshToken } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as RefreshedAccessToken;
    },
    async logout(refreshToken: string): Promise<void> {
      const response = await client.POST("/api/auth/logout", { body: { refresh_token: refreshToken } });
      if (!response.response.ok) await throwForApiError(response.response, response.error);
    }
  };
}
