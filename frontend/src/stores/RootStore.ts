import { apiClient } from "../services/apiClient";
import { AgentActivityStore } from "./AgentActivityStore";
import { AppStatusStore } from "./AppStatusStore";
import { AuthStore } from "./AuthStore";
import { ChatStore } from "./ChatStore";
import { DashboardStore } from "./DashboardStore";
import { KnowledgeStore } from "./KnowledgeStore";
import { ReminderStore } from "./ReminderStore";
import { SettingsStore } from "./SettingsStore";
import { TaskStore } from "./TaskStore";

export interface RootStoreOverrides {
  authStore?: AuthStore;
  appStatusStore?: AppStatusStore;
  dashboardStore?: DashboardStore;
  taskStore?: TaskStore;
  reminderStore?: ReminderStore;
  chatStore?: ChatStore;
  agentActivityStore?: AgentActivityStore;
  settingsStore?: SettingsStore;
  knowledgeStore?: KnowledgeStore;
}

export class RootStore {
  readonly authStore: AuthStore;
  readonly appStatusStore: AppStatusStore;
  readonly dashboardStore: DashboardStore;
  readonly taskStore: TaskStore;
  readonly reminderStore: ReminderStore;
  readonly chatStore: ChatStore;
  readonly agentActivityStore: AgentActivityStore;
  readonly settingsStore: SettingsStore;
  readonly knowledgeStore: KnowledgeStore;

  constructor(appStatusStoreOrOverrides?: AppStatusStore | RootStoreOverrides) {
    const overrides: RootStoreOverrides =
      appStatusStoreOrOverrides instanceof AppStatusStore
        ? { appStatusStore: appStatusStoreOrOverrides }
        : (appStatusStoreOrOverrides ?? {});

    this.authStore = overrides.authStore ?? new AuthStore();
    this.appStatusStore = overrides.appStatusStore ?? new AppStatusStore();
    this.dashboardStore = overrides.dashboardStore ?? new DashboardStore();
    this.taskStore = overrides.taskStore ?? new TaskStore();
    this.reminderStore = overrides.reminderStore ?? new ReminderStore();
    this.chatStore = overrides.chatStore ?? new ChatStore();
    this.agentActivityStore = overrides.agentActivityStore ?? new AgentActivityStore();
    this.settingsStore = overrides.settingsStore ?? new SettingsStore();
    this.knowledgeStore = overrides.knowledgeStore ?? new KnowledgeStore();

    apiClient.setTokenProvider(() => this.authStore.token);
    apiClient.setUnauthorizedHandler((failedToken) => {
      if (failedToken && failedToken === this.authStore.token) {
        this.authStore.logout();
      }
    });
    this.authStore.setOnLogout(() => {
      this.resetUserStores();
    });
    this.chatStore.setOnMutation(() => {
      this.taskStore.clearFeedback();
      this.reminderStore.clearFeedback?.();
    });
  }

  dispose(): void {
    apiClient.setTokenProvider(null);
    apiClient.setUnauthorizedHandler(null);
  }

  resetUserStores(): void {
    this.dashboardStore.reset();
    this.taskStore.reset();
    this.reminderStore.reset();
    this.chatStore.reset();
    this.agentActivityStore.reset();
    this.settingsStore.reset();
    this.knowledgeStore.reset();
  }
}
