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
  private unauthorizedHandler: ((failedToken: string | null) => void) | null = null;

  constructor(baseUrl = DEFAULT_BASE_URL) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  setTokenProvider(provider: (() => string | null) | null): void {
    this.tokenProvider = provider;
  }

  setUnauthorizedHandler(handler: ((failedToken: string | null) => void) | null): void {
    this.unauthorizedHandler = handler;
  }

  async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const { method = "GET", body, signal, headers = {}, skipAuth = false } = options;
    const url = `${this.baseUrl}${path.startsWith("/") ? path : `/${path}`}`;

    const requestHeaders: Record<string, string> = {
      Accept: "application/json",
      ...headers,
    };

    let usedToken: string | null = null;
    if (!skipAuth && this.tokenProvider) {
      usedToken = this.tokenProvider();
      if (usedToken) {
        requestHeaders.Authorization = `Bearer ${usedToken}`;
      }
    }

    let requestBody: BodyInit | undefined;
    if (body instanceof FormData) {
      requestBody = body;
    } else if (body !== undefined) {
      requestHeaders["Content-Type"] = "application/json";
      requestBody = JSON.stringify(body);
    }

    const response = await fetch(url, {
      method,
      headers: requestHeaders,
      body: requestBody,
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

      if (!skipAuth && response.status === 401) {
        this.unauthorizedHandler?.(usedToken);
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
