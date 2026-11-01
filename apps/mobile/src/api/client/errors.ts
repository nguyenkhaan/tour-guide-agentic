export type ApiErrorKind =
  | "validation_error"
  | "unauthorized"
  | "conflict"
  | "unavailable"
  | "server"
  | "unexpected";

export class ApiClientError extends Error {
  constructor(
    public readonly kind: ApiErrorKind,
    message: string,
    public readonly status?: number
  ) {
    super(message);
    this.name = "ApiClientError";
  }
}

export function asApiClientError(error: unknown): ApiClientError {
  if (error instanceof ApiClientError) return error;
  return new ApiClientError("unexpected", "Đã xảy ra lỗi không xác định");
}
