import { makeAutoObservable, runInAction } from "mobx";
import { MemoryService, memoryService } from "../services/memoryService";
import type { MemoryItem } from "../types/domain";

export class SettingsStore {
  memories: MemoryItem[] = [];
  isLoading = false;
  isSaving = false;
  errorMessage: string | null = null;
  successMessage: string | null = null;
  private readonly memoryApi: MemoryService;

  constructor(memoryApi: MemoryService = memoryService) {
    this.memoryApi = memoryApi;
    makeAutoObservable(this, {}, { autoBind: true });
  }

  async loadMemories(): Promise<void> {
    this.isLoading = true;
    this.errorMessage = null;
    try {
      const items = await this.memoryApi.listMemories();
      runInAction(() => {
        this.memories = items;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load saved memories.";
        this.isLoading = false;
      });
    }
  }

  async saveMemory(payload: {
    category: string;
    content: string;
    consented: boolean;
  }): Promise<boolean> {
    if (this.isSaving) return false;
    this.isSaving = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const saved = await this.memoryApi.saveMemory({
        category: payload.category,
        content: payload.content,
        consent_metadata: { consented: payload.consented, source: "web_settings" },
      });
      runInAction(() => {
        this.memories = [saved, ...this.memories];
        this.successMessage = "Preference memory saved.";
        this.isSaving = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to save memory.";
        this.isSaving = false;
      });
      return false;
    }
  }

  async deleteMemory(memoryId: string): Promise<void> {
    this.errorMessage = null;
    try {
      await this.memoryApi.deleteMemory(memoryId);
      runInAction(() => {
        this.memories = this.memories.filter((m) => m.id !== memoryId);
        this.successMessage = "Memory deleted.";
      });
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to delete memory.";
      });
    }
  }

  reset(): void {
    this.memories = [];
    this.isLoading = false;
    this.isSaving = false;
    this.errorMessage = null;
    this.successMessage = null;
  }
}
