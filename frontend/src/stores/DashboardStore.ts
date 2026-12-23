import { makeAutoObservable, runInAction } from "mobx";
import { DashboardService, dashboardService } from "../services/dashboardService";
import type { DashboardSummary } from "../types/domain";

export class DashboardStore {
  summary: DashboardSummary | null = null;
  isLoading = false;
  errorMessage: string | null = null;
  private activeToken = 0;
  private readonly dashboardApi: DashboardService;

  constructor(dashboardApi: DashboardService = dashboardService) {
    this.dashboardApi = dashboardApi;
    makeAutoObservable(this, {}, { autoBind: true });
  }

  get isEmpty(): boolean {
    return (
      this.summary !== null &&
      this.summary.tasks_total === 0 &&
      this.summary.reminders_scheduled === 0 &&
      this.summary.reminders_delivered === 0 &&
      this.summary.reminders_failed === 0
    );
  }

  async loadSummary(): Promise<void> {
    const token = ++this.activeToken;
    this.isLoading = true;
    this.errorMessage = null;
    try {
      const data = await this.dashboardApi.getSummary();
      runInAction(() => {
        if (token !== this.activeToken) return;
        this.summary = data;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeToken) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load dashboard metrics.";
        this.isLoading = false;
      });
    }
  }

  reset(): void {
    this.activeToken += 1;
    this.summary = null;
    this.isLoading = false;
    this.errorMessage = null;
  }
}
