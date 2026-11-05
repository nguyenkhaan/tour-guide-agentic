import createClient from "openapi-fetch";

import type { components, paths } from "../generated/schema";
import { createConfiguredFetch, throwForApiError, type HttpClientOptions } from "./http";

export type Liveness = components["schemas"]["LivenessResponse"];
export type Session = components["schemas"]["SessionResponse"];

export type StatusApi = {
  getLiveness(): Promise<Liveness>;
  getSession(): Promise<Session>;
};

export function createTourGuideApi(options: HttpClientOptions = {}): StatusApi {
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
    }
  };
}
