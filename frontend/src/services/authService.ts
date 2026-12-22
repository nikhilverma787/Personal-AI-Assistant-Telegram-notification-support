import type { AuthResponse, TelegramLinkCode, User } from "../types/domain";
import { apiClient, type ApiClient } from "./apiClient";

export class AuthService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  login(email: string, password: string): Promise<AuthResponse> {
    return this.client.request<AuthResponse>("/api/v1/auth/login", {
      method: "POST",
      body: { email, password },
      skipAuth: true,
    });
  }

  register(payload: {
    email: string;
    password: string;
    display_name: string;
    timezone: string;
  }): Promise<AuthResponse> {
    return this.client.request<AuthResponse>("/api/v1/auth/register", {
      method: "POST",
      body: payload,
      skipAuth: true,
    });
  }

  getMe(): Promise<User> {
    return this.client.request<User>("/api/v1/auth/me");
  }

  updateProfile(payload: { display_name?: string; timezone?: string }): Promise<User> {
    return this.client.request<User>("/api/v1/auth/me", {
      method: "PATCH",
      body: payload,
    });
  }

  createTelegramLinkCode(): Promise<TelegramLinkCode> {
    return this.client.request<TelegramLinkCode>("/api/v1/auth/telegram-link-code", {
      method: "POST",
    });
  }

  syncTelegramLink(): Promise<User> {
    return this.client.request<User>("/api/v1/auth/telegram-link-sync", {
      method: "POST",
    });
  }
}

export const authService = new AuthService();
