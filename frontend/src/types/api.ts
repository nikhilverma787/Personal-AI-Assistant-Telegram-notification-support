export interface ApiErrorPayload {
  error: {
    code: string;
    message: string;
    request_id?: string | null;
    details?: Record<string, unknown>;
  };
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string | null;

  constructor(
    message: string,
    status: number,
    code = "api_error",
    requestId?: string | null,
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}
