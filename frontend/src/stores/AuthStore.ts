import { makeAutoObservable, runInAction } from "mobx";
import { AuthService, authService } from "../services/authService";
import { ApiClientError } from "../types/api";
import type { TelegramLinkCode, User } from "../types/domain";

const TOKEN_STORAGE_KEY = "pa_assistant_auth_token";

function readStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage unavailability in constrained test contexts
  }
}

export class AuthStore {
  token: string | null = readStoredToken();
  user: User | null = null;
  isLoading = false;
  isSubmitting = false;
  isSyncingTelegram = false;
  errorMessage: string | null = null;
  telegramLinkCode: TelegramLinkCode | null = null;
  private readonly authApi: AuthService;
  private onLogoutCallback?: () => void;

  constructor(authApi: AuthService = authService) {
    this.authApi = authApi;
    makeAutoObservable<AuthStore, "authApi" | "onLogoutCallback">(
      this,
      { authApi: false, onLogoutCallback: false, setOnLogout: false },
      { autoBind: true },
    );
  }

  setOnLogout(callback: () => void): void {
    this.onLogoutCallback = callback;
  }

  get isAuthenticated(): boolean {
    return Boolean(this.token);
  }

  get userTimezone(): string {
    return this.user?.timezone || "UTC";
  }

  async initialize(): Promise<void> {
    if (!this.token || this.user || this.isLoading) {
      return;
    }
    this.isLoading = true;
    try {
      const profile = await this.authApi.getMe();
      runInAction(() => {
        this.user = profile;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        const isAuthFailure =
          error instanceof ApiClientError &&
          (error.status === 401 || error.status === 403);
        if (isAuthFailure) {
          this.logout();
        } else {
          this.errorMessage =
            error instanceof Error ? error.message : "Could not load user profile.";
        }
        this.isLoading = false;
      });
    }
  }

  async login(email: string, password: string): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    try {
      const res = await this.authApi.login(email, password);
      runInAction(() => {
        this.token = res.access_token;
        this.user = res.user;
        writeStoredToken(res.access_token);
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Invalid email or password.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async register(payload: {
    email: string;
    password: string;
    display_name: string;
    timezone: string;
  }): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    try {
      const res = await this.authApi.register(payload);
      runInAction(() => {
        this.token = res.access_token;
        this.user = res.user;
        writeStoredToken(res.access_token);
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Account registration failed.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async updateProfile(payload: {
    display_name?: string;
    timezone?: string;
  }): Promise<boolean> {
    this.isSubmitting = true;
    this.errorMessage = null;
    try {
      const updated = await this.authApi.updateProfile(payload);
      runInAction(() => {
        this.user = updated;
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to update profile.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async generateTelegramLinkCode(): Promise<void> {
    this.errorMessage = null;
    try {
      const code = await this.authApi.createTelegramLinkCode();
      runInAction(() => {
        this.telegramLinkCode = code;
      });
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error
            ? error.message
            : "Could not generate Telegram link code.";
      });
    }
  }

  async syncTelegramLink(): Promise<boolean> {
    if (this.isSyncingTelegram) return false;
    this.isSyncingTelegram = true;
    this.errorMessage = null;
    try {
      const updated = await this.authApi.syncTelegramLink();
      runInAction(() => {
        this.user = updated;
        this.telegramLinkCode = null;
        this.isSyncingTelegram = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Could not verify Telegram link yet.";
        this.isSyncingTelegram = false;
      });
      return false;
    }
  }

  logout(): void {
    this.token = null;
    this.user = null;
    this.telegramLinkCode = null;
    this.errorMessage = null;
    writeStoredToken(null);
    this.onLogoutCallback?.();
  }
}
