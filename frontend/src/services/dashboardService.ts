import type { DashboardSummary } from "../types/domain";
import { apiClient, type ApiClient } from "./apiClient";

export class DashboardService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  getSummary(): Promise<DashboardSummary> {
    return this.client.request<DashboardSummary>("/api/v1/dashboard");
  }
}

export const dashboardService = new DashboardService();
