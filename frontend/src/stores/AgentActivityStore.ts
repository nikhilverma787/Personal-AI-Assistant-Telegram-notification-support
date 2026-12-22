import { makeAutoObservable, runInAction } from "mobx";
import { AgentActivityService, agentActivityService } from "../services/chatService";
import type { AgentRun } from "../types/domain";

export class AgentActivityStore {
  runs: AgentRun[] = [];
  isLoading = false;
  errorMessage: string | null = null;
  private activeToken = 0;
  private readonly activityApi: AgentActivityService;

  constructor(activityApi: AgentActivityService = agentActivityService) {
    this.activityApi = activityApi;
    makeAutoObservable(this, {}, { autoBind: true });
  }

  async loadRuns(): Promise<void> {
    const token = ++this.activeToken;
    this.isLoading = true;
    this.errorMessage = null;
    try {
      const items = await this.activityApi.listAgentRuns();
      runInAction(() => {
        if (token !== this.activeToken) return;
        this.runs = items;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeToken) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load agent activity.";
        this.isLoading = false;
      });
    }
  }

  reset(): void {
    this.activeToken += 1;
    this.runs = [];
    this.isLoading = false;
    this.errorMessage = null;
  }
}
