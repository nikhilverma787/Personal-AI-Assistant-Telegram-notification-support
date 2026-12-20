import { ApiClientError, type ApiErrorPayload } from "../types/api";

const DEFAULT_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  headers?: Record<string, string>;
  skipAuth?: boolean;
}

export class ApiClient {
  private readonly baseUrl: string;
  private tokenProvider: (() => string | null) | null = null;
  private unauthorizedHandler: (() => void) | null = null;

  constructor(baseUrl = DEFAULT_BASE_URL) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  setTokenProvider(provider: () => string | null): void {
    this.tokenProvider = provider;
  }

  setUnauthorizedHandler(handler: () => void): void {
    this.unauthorizedHandler = handler;
  }

  async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const { method = "GET", body, signal, headers = {}, skipAuth = false } = options;
    const url = `${this.baseUrl}${path.startsWith("/") ? path : `/${path}`}`;

    const requestHeaders: Record<string, string> = {
      Accept: "application/json",
      ...headers,
    };

    if (!skipAuth && this.tokenProvider) {
      const token = this.tokenProvider();
      if (token) {
        requestHeaders.Authorization = `Bearer ${token}`;
      }
    }

    let serializedBody: string | undefined;
    if (body !== undefined) {
      requestHeaders["Content-Type"] = "application/json";
      serializedBody = JSON.stringify(body);
    }

    const response = await fetch(url, {
      method,
      headers: requestHeaders,
      body: serializedBody,
      signal,
    });

    if (!response.ok) {
      let message = `Request failed with status ${response.status}`;
      let code = `http_${response.status}`;
      let requestId: string | null | undefined;

      try {
        const parsed = (await response.json()) as Partial<ApiErrorPayload>;
        if (parsed.error) {
          message = parsed.error.message || message;
          code = parsed.error.code || code;
          requestId = parsed.error.request_id;
        }
      } catch {
        // Response body was not JSON; preserve status-based error.
      }

      const loweredMessage = message.toLowerCase();
      if (
        !skipAuth &&
        (response.status === 401 ||
          (response.status === 403 &&
            (loweredMessage.includes("token") || loweredMessage.includes("auth"))))
      ) {
        this.unauthorizedHandler?.();
      }

      throw new ApiClientError(message, response.status, code, requestId);
    }

    if (response.status === 204) {
      return undefined as T;
    }

    return (await response.json()) as T;
  }
}

export const apiClient = new ApiClient();
