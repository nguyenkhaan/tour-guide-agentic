import createClient from "openapi-fetch";

import type { components, paths } from "../generated/schema";
import { createConfiguredFetch, throwForApiError, type HttpClientOptions } from "./http";

export type BookingHold = components["schemas"]["HoldBookingResponse"];
export type BookingRecord = components["schemas"]["BookingRecordResponse"];
export type BookingApproval = components["schemas"]["ApprovalResponse"];
export type BookingHistory = components["schemas"]["BookingHistoryResponse"];
export type BookingSearch = components["schemas"]["SearchAvailabilityResponse"];
export type BookingReleaseHold = components["schemas"]["ReleaseHoldResponse"];
type Schemas = components["schemas"];

export function createBookingApi(options: HttpClientOptions = {}) {
  const transport = createConfiguredFetch(options);
  const client = createClient<paths>({ baseUrl: transport.baseUrl, fetch: transport.fetch });
  return {
    async history(tripId: string): Promise<BookingHistory> {
      const result = await client.GET("/api/trips/{trip_id}/booking", { params: { path: { trip_id: tripId } } });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async search(tripId: string): Promise<BookingSearch> {
      const result = await client.POST("/api/trips/{trip_id}/booking/search", { params: { path: { trip_id: tripId } }, body: { service_type: "stay" } });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async hold(tripId: string, body: Schemas["HoldBookingRequest"]): Promise<BookingHold> {
      const result = await client.POST("/api/trips/{trip_id}/booking/hold", { params: { path: { trip_id: tripId } }, body });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async refreshHold(tripId: string, body: Schemas["RefreshHoldRequest"]): Promise<BookingHold> {
      const result = await client.POST("/api/trips/{trip_id}/booking/refresh-hold", { params: { path: { trip_id: tripId } }, body });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async releaseHold(tripId: string, body: Schemas["ReleaseHoldRequest"]): Promise<BookingReleaseHold> {
      const result = await client.POST("/api/trips/{trip_id}/booking/release-hold", { params: { path: { trip_id: tripId } }, body });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async approve(tripId: string, body: Schemas["IssueApprovalRequest"]): Promise<BookingApproval> {
      const result = await client.POST("/api/trips/{trip_id}/booking/approval", { params: { path: { trip_id: tripId } }, body });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async confirm(tripId: string, body: Schemas["ConfirmBookingRequest"]): Promise<BookingRecord> {
      const result = await client.POST("/api/trips/{trip_id}/booking/confirm", { params: { path: { trip_id: tripId } }, body });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    },
    async cancel(tripId: string, body: Schemas["CancelBookingRequest"]): Promise<BookingRecord> {
      const result = await client.POST("/api/trips/{trip_id}/booking/cancel", { params: { path: { trip_id: tripId } }, body });
      if (!result.response.ok || !result.data) await throwForApiError(result.response, result.error);
      return result.data!;
    }
  };
}

export type BookingApi = ReturnType<typeof createBookingApi>;
