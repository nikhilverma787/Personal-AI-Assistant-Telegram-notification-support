import type { LivenessStatus, ReadinessStatus } from "../types/health";
import { apiClient, type ApiClient } from "./apiClient";

export class HealthService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  getLiveness(signal?: AbortSignal): Promise<LivenessStatus> {
    return this.client.request<LivenessStatus>("/health/live", { signal });
  }

  getReadiness(signal?: AbortSignal): Promise<ReadinessStatus> {
    return this.client.request<ReadinessStatus>("/health/ready", { signal });
  }
}

export const healthService = new HealthService();
