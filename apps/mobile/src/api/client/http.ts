import { getApiBaseUrl } from "../../config/environment";
import { ApiClientError, type ApiErrorKind } from "./errors";

type ErrorEnvelope = { detail?: unknown };
export type AuthTokenProvider = () => string | undefined;
export type AccessTokenRefresher = () => Promise<boolean>;

export type HttpClientOptions = {
  baseUrl?: string;
  timeoutMs?: number;
  agentTimeoutMs?: number;
  getAccessToken?: AuthTokenProvider;
  refreshAccessToken?: AccessTokenRefresher;
  getSessionVersion?: () => number;
  sessionVersion?: number;
};

export type ConfiguredFetch = (
  input: Parameters<typeof fetch>[0],
  init?: Parameters<typeof fetch>[1]
) => ReturnType<typeof fetch>;

function detailFrom(value: unknown): string | undefined {
  if (!value || typeof value !== "object") return undefined;
  const detail = (value as ErrorEnvelope).detail;
  return typeof detail === "string" ? detail : undefined;
}

function shouldRefreshAfterUnauthorized(request: Request, hasAccessToken: boolean): boolean {
  if (!hasAccessToken) return false;
  const path = new URL(request.url).pathname;
  return !path.startsWith("/api/auth/password-reset/") && !["/api/auth/login", "/api/auth/register", "/api/auth/refresh"].includes(path);
}

export function errorKindForStatus(status: number): ApiErrorKind {
  if (status === 401) return "unauthorized";
  if (status === 409) return "conflict";
  if (status === 422) return "validation_error";
  if (status === 503) return "unavailable";
  if (status >= 500) return "server";
  return "unexpected";
}

export function createConfiguredFetch(options: HttpClientOptions = {}): {
  baseUrl: string;
  fetch: ConfiguredFetch;
} {
  const baseUrl = getApiBaseUrl(options.baseUrl);
  const timeoutMs = options.timeoutMs ?? 10_000;

  const configuredFetch: ConfiguredFetch = async (input, init) => {
    const sessionVersion = options.sessionVersion ?? options.getSessionVersion?.();
    const assertCurrentSession = () => {
      if (options.getSessionVersion && options.getSessionVersion() !== sessionVersion) {
        throw new ApiClientError("cancelled", "Phiên đăng nhập đã thay đổi");
      }
    };
    assertCurrentSession();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const sourceRequest = new Request(input, init);
    // A caller-supplied signal (e.g. the "Hủy" button) cancels the request; report it as cancelled.
    const callerSignal = init?.signal ?? (input instanceof Request ? input.signal : undefined);
    const cancelByCaller = () => controller.abort();
    if (callerSignal?.aborted) controller.abort();
    callerSignal?.addEventListener("abort", cancelByCaller);

    const requestWithCurrentAccessToken = () => {
      const headers = new Headers(sourceRequest.headers);
      const token = options.getAccessToken?.();
      if (token) headers.set("Authorization", `Bearer ${token}`);
      return { request: new Request(sourceRequest.clone(), { headers, signal: controller.signal }), token };
    };

    try {
      const firstAttempt = requestWithCurrentAccessToken();
      const response = await fetch(firstAttempt.request);
      assertCurrentSession();
      if (response.status !== 401 || !shouldRefreshAfterUnauthorized(firstAttempt.request, Boolean(firstAttempt.token))) {
        return response;
      }

      const refreshed = await options.refreshAccessToken?.();
      assertCurrentSession();
      if (!refreshed) return response;
      if (callerSignal?.aborted) throw new ApiClientError("cancelled", "Đã hủy yêu cầu");
      if (controller.signal.aborted) throw new ApiClientError("unavailable", "Máy chủ phản hồi quá lâu");
      const retried = await fetch(requestWithCurrentAccessToken().request);
      assertCurrentSession();
      return retried;
    } catch (error) {
      if (error instanceof ApiClientError) throw error;
      assertCurrentSession();
      if (error instanceof DOMException && error.name === "AbortError") {
        if (callerSignal?.aborted) throw new ApiClientError("cancelled", "Đã hủy yêu cầu");
        throw new ApiClientError("unavailable", "Máy chủ phản hồi quá lâu");
      }
      throw new ApiClientError("unavailable", "Không thể kết nối máy chủ");
    } finally {
      clearTimeout(timer);
      callerSignal?.removeEventListener("abort", cancelByCaller);
    }
  };

  return { baseUrl, fetch: configuredFetch };
}

export async function throwForApiError(response: Response, parsedBody?: unknown): Promise<never> {
  let body = parsedBody;
  if (body === undefined) {
    try {
      body = await response.clone().json();
    } catch {
      body = undefined;
    }
  }
  throw new ApiClientError(
    errorKindForStatus(response.status),
    detailFrom(body) ?? "Máy chủ trả về phản hồi không hợp lệ",
    response.status
  );
}
