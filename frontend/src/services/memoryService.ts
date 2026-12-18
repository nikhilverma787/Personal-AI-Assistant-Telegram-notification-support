import type { MemoryItem } from "../types/domain";
import { apiClient, type ApiClient } from "./apiClient";

export class MemoryService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  listMemories(query?: string): Promise<MemoryItem[]> {
    const qs = query?.trim() ? `?query=${encodeURIComponent(query.trim())}` : "";
    return this.client.request<MemoryItem[]>(`/api/v1/memories${qs}`);
  }

  saveMemory(payload: {
    category: string;
    content: string;
    consent_metadata: { consented: boolean; source: string };
  }): Promise<MemoryItem> {
    return this.client.request<MemoryItem>("/api/v1/memories", {
      method: "POST",
      body: payload,
    });
  }

  deleteMemory(memoryId: string): Promise<void> {
    return this.client.request<void>(`/api/v1/memories/${memoryId}`, {
      method: "DELETE",
    });
  }
}

export const memoryService = new MemoryService();
