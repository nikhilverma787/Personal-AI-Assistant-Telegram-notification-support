import { makeAutoObservable, runInAction } from "mobx";
import { MemoryService, memoryService } from "../services/memoryService";
import type { MemoryItem } from "../types/domain";

export class SettingsStore {
  memories: MemoryItem[] = [];
  searchQuery = "";
  isLoading = false;
  isSaving = false;
  isDeleting = false;
  errorMessage: string | null = null;
  successMessage: string | null = null;
  private activeToken = 0;
  private sessionEpoch = 0;
  private readonly memoryApi: MemoryService;

  constructor(memoryApi: MemoryService = memoryService) {
    this.memoryApi = memoryApi;
    makeAutoObservable<SettingsStore, "memoryApi" | "sessionEpoch">(
      this,
      { memoryApi: false, sessionEpoch: false },
      { autoBind: true },
    );
  }

  clearFeedback(): void {
    this.errorMessage = null;
    this.successMessage = null;
  }

  async loadMemories(query?: string): Promise<void> {
    const token = ++this.activeToken;
    const epoch = this.sessionEpoch;
    this.isLoading = true;
    this.errorMessage = null;
    try {
      const items = await this.memoryApi.listMemories(query ?? this.searchQuery);
      runInAction(() => {
        if (token !== this.activeToken || epoch !== this.sessionEpoch) return;
        this.memories = items;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeToken || epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load saved memories.";
        this.isLoading = false;
      });
    }
  }

  setSearchQuery(query: string): void {
    this.searchQuery = query;
  }

  async saveMemory(payload: {
    category: string;
    content: string;
    consented: boolean;
  }): Promise<boolean> {
    if (this.isSaving) return false;
    const trimmedCategory = payload.category.trim();
    const trimmedContent = payload.content.trim();
    if (!trimmedCategory || !trimmedContent) {
      this.errorMessage = "Memory category and content are required.";
      return false;
    }
    if (!payload.consented) {
      this.errorMessage = "Please check the consent box before saving a memory.";
      return false;
    }
    const epoch = this.sessionEpoch;
    this.isSaving = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const saved = await this.memoryApi.saveMemory({
        category: trimmedCategory,
        content: trimmedContent,
        consent_metadata: { consented: payload.consented, source: "web_settings" },
      });
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.activeToken += 1;
        this.isLoading = false;
        this.memories = [saved, ...this.memories];
        this.successMessage = "Preference memory saved.";
        this.isSaving = false;
      });
      return epoch === this.sessionEpoch;
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to save memory.";
        this.isSaving = false;
      });
      return false;
    }
  }

  async deleteMemory(memoryId: string): Promise<boolean> {
    if (this.isDeleting) return false;
    const epoch = this.sessionEpoch;
    this.isDeleting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      await this.memoryApi.deleteMemory(memoryId);
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.activeToken += 1;
        this.isLoading = false;
        this.memories = this.memories.filter((m) => m.id !== memoryId);
        this.successMessage = "Memory deleted.";
        this.isDeleting = false;
      });
      return epoch === this.sessionEpoch;
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to delete memory.";
        this.isDeleting = false;
      });
      return false;
    }
  }

  reset(): void {
    this.sessionEpoch += 1;
    this.activeToken += 1;
    this.memories = [];
    this.searchQuery = "";
    this.isLoading = false;
    this.isSaving = false;
    this.isDeleting = false;
    this.errorMessage = null;
    this.successMessage = null;
  }
}
