import createClient from "openapi-fetch";

import type { components, paths } from "../generated/schema";
import { createConfiguredFetch, throwForApiError, type HttpClientOptions } from "./http";

export type Liveness = components["schemas"]["LivenessResponse"];
export type Session = components["schemas"]["SessionResponse"];
export type NarrationRequest = components["schemas"]["NarrationRequest"];
export type NarrationResponse = components["schemas"]["NarrationResponse"];

export type StatusApi = {
  getLiveness(): Promise<Liveness>;
  getSession(): Promise<Session>;
};

export type NarrationApi = {
  narrate(body: NarrationRequest): Promise<NarrationResponse>;
};

export function createTourGuideApi(options: HttpClientOptions = {}): StatusApi & NarrationApi {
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
    async narrate(body: NarrationRequest): Promise<NarrationResponse> {
      const response = await client.POST("/api/narration", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as NarrationResponse;
    },
  };
}
