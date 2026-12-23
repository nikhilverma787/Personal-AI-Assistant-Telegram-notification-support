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
  isGeneratingLinkCode = false;
  errorMessage: string | null = null;
  telegramLinkCode: TelegramLinkCode | null = null;
  private sessionEpoch = 0;
  private readonly authApi: AuthService;
  private onLogoutCallback?: () => void;

  constructor(authApi: AuthService = authService) {
    this.authApi = authApi;
    makeAutoObservable<AuthStore, "authApi" | "onLogoutCallback" | "sessionEpoch">(
      this,
      {
        authApi: false,
        onLogoutCallback: false,
        sessionEpoch: false,
        setOnLogout: false,
      },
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

  clearError(): void {
    this.errorMessage = null;
  }

  async initialize(): Promise<void> {
    if (!this.token || this.user || this.isLoading) {
      return;
    }
    const epoch = this.sessionEpoch;
    this.isLoading = true;
    this.errorMessage = null;
    try {
      const profile = await this.authApi.getMe();
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.user = profile;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        const isAuthFailure =
          error instanceof ApiClientError &&
          (error.status === 401 || error.status === 403);
        if (isAuthFailure && this.token) {
          this.logout();
          return;
        }
        this.errorMessage =
          error instanceof Error ? error.message : "Could not load user profile.";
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
        this.sessionEpoch += 1;
        this.token = res.access_token;
        this.user = res.user;
        this.isLoading = false;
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
        this.sessionEpoch += 1;
        this.token = res.access_token;
        this.user = res.user;
        this.isLoading = false;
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
    if (this.isSubmitting) return false;
    const epoch = this.sessionEpoch;
    this.isSubmitting = true;
    this.errorMessage = null;
    try {
      const updated = await this.authApi.updateProfile(payload);
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.user = updated;
        this.isSubmitting = false;
      });
      return epoch === this.sessionEpoch;
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to update profile.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async generateTelegramLinkCode(): Promise<void> {
    if (this.isGeneratingLinkCode) return;
    const epoch = this.sessionEpoch;
    this.isGeneratingLinkCode = true;
    this.errorMessage = null;
    try {
      const code = await this.authApi.createTelegramLinkCode();
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.telegramLinkCode = code;
        this.isGeneratingLinkCode = false;
      });
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error
            ? error.message
            : "Could not generate Telegram link code.";
        this.isGeneratingLinkCode = false;
      });
    }
  }

  async syncTelegramLink(): Promise<boolean> {
    if (this.isSyncingTelegram) return false;
    const epoch = this.sessionEpoch;
    this.isSyncingTelegram = true;
    this.errorMessage = null;
    try {
      const updated = await this.authApi.syncTelegramLink();
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.user = updated;
        this.telegramLinkCode = null;
        this.isSyncingTelegram = false;
      });
      return epoch === this.sessionEpoch;
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Could not verify Telegram link yet.";
        this.isSyncingTelegram = false;
      });
      return false;
    }
  }

  logout(): void {
    this.sessionEpoch += 1;
    this.token = null;
    this.user = null;
    this.telegramLinkCode = null;
    this.errorMessage = null;
    this.isLoading = false;
    this.isSubmitting = false;
    this.isSyncingTelegram = false;
    this.isGeneratingLinkCode = false;
    writeStoredToken(null);
    this.onLogoutCallback?.();
  }
}
