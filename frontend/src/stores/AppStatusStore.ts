import { makeAutoObservable, runInAction } from "mobx";
import { HealthService, healthService } from "../services/healthService";
import type { LivenessStatus, ReadinessStatus } from "../types/health";

export class AppStatusStore {
  liveness: LivenessStatus | null = null;
  readiness: ReadinessStatus | null = null;
  isLoading = false;
  errorMessage: string | null = null;
  private activeRequestToken = 0;
  private readonly healthApi: HealthService;

  constructor(healthApi: HealthService = healthService) {
    this.healthApi = healthApi;
    makeAutoObservable(this, {}, { autoBind: true });
  }

  get isBackendHealthy(): boolean {
    return (
      this.liveness?.status === "ok" &&
      this.readiness?.status === "ready" &&
      this.readiness.checks.database === "ok"
    );
  }

  async refreshStatus(): Promise<void> {
    const requestToken = ++this.activeRequestToken;
    this.isLoading = true;
    this.errorMessage = null;

    try {
      const [liveness, readiness] = await Promise.all([
        this.healthApi.getLiveness(),
        this.healthApi.getReadiness(),
      ]);

      runInAction(() => {
        if (requestToken !== this.activeRequestToken) {
          return;
        }
        this.liveness = liveness;
        this.readiness = readiness;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        if (requestToken !== this.activeRequestToken) {
          return;
        }
        this.liveness = null;
        this.readiness = null;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to verify backend health.";
        this.isLoading = false;
      });
    }
  }

  reset(): void {
    this.activeRequestToken += 1;
    this.liveness = null;
    this.readiness = null;
    this.isLoading = false;
    this.errorMessage = null;
  }
}
