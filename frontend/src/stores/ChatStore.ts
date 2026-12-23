import { makeAutoObservable, runInAction } from "mobx";
import { ChatService, chatService } from "../services/chatService";
import type {
  ChatMessageItem,
  Conversation,
  PendingToolCall,
  ToolExecution,
} from "../types/domain";

export interface TokenBudgetSnapshot {
  inputTokens: number;
  outputTokens: number;
  totalTokens: number;
  tokenBudget: number;
}

export class ChatStore {
  conversations: Conversation[] = [];
  activeConversationId: string | null = null;
  messages: ChatMessageItem[] = [];
  lastToolExecutions: ToolExecution[] = [];
  lastTokenUsage: TokenBudgetSnapshot | null = null;
  awaitingConfirmation = false;
  confirmationPrompt: string | null = null;
  pendingToolCalls: PendingToolCall[] = [];
  isLoadingHistory = false;
  isSending = false;
  errorMessage: string | null = null;
  private activeHistoryToken = 0;
  private conversationsRefreshToken = 0;
  private sessionEpoch = 0;
  private conversationEpoch = 0;
  private readonly chatApi: ChatService;
  private onMutationCallback?: () => void;

  constructor(chatApi: ChatService = chatService) {
    this.chatApi = chatApi;
    makeAutoObservable<
      ChatStore,
      | "chatApi"
      | "onMutationCallback"
      | "sessionEpoch"
      | "conversationEpoch"
      | "conversationsRefreshToken"
    >(
      this,
      {
        chatApi: false,
        onMutationCallback: false,
        sessionEpoch: false,
        conversationEpoch: false,
        conversationsRefreshToken: false,
        setOnMutation: false,
      },
      { autoBind: true },
    );
  }

  setOnMutation(callback: () => void): void {
    this.onMutationCallback = callback;
  }

  async loadConversations(): Promise<void> {
    if (this.isLoadingHistory || this.isSending) return;
    const token = ++this.activeHistoryToken;
    const listToken = ++this.conversationsRefreshToken;
    const epoch = this.sessionEpoch;
    this.isLoadingHistory = true;
    this.errorMessage = null;
    try {
      const list = await this.chatApi.listConversations();
      let conversationToLoad: string | null = null;
      runInAction(() => {
        if (
          token !== this.activeHistoryToken ||
          epoch !== this.sessionEpoch ||
          this.isSending
        ) {
          return;
        }
        if (listToken === this.conversationsRefreshToken) {
          this.conversations = list;
        }
        if (!this.activeConversationId && this.conversations.length > 0) {
          this.activeConversationId = this.conversations[0].id;
          this.conversationEpoch += 1;
        }
        this.restorePendingConfirmationFor(this.activeConversationId);
        conversationToLoad = this.activeConversationId;
        this.isLoadingHistory = false;
      });
      if (
        conversationToLoad &&
        token === this.activeHistoryToken &&
        epoch === this.sessionEpoch &&
        !this.isSending
      ) {
        await this.loadMessages(conversationToLoad);
      }
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeHistoryToken || epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load conversations.";
        this.isLoadingHistory = false;
      });
    }
  }

  private restorePendingConfirmationFor(conversationId: string | null): void {
    if (!conversationId) {
      this.awaitingConfirmation = false;
      this.confirmationPrompt = null;
      this.pendingToolCalls = [];
      return;
    }
    const conv = this.conversations.find((c) => c.id === conversationId);
    const pending = conv?.pending_confirmation ?? [];
    if (pending.length > 0) {
      const alreadyMatching =
        this.awaitingConfirmation &&
        this.confirmationPrompt !== null &&
        this.pendingToolCalls.length === pending.length &&
        this.pendingToolCalls.every((p, idx) => p.id === pending[idx]?.id);
      this.awaitingConfirmation = true;
      this.pendingToolCalls = pending;
      if (!alreadyMatching) {
        this.confirmationPrompt =
          "Confirmation required before executing pending sensitive action(s).";
      }
    } else {
      this.awaitingConfirmation = false;
      this.confirmationPrompt = null;
      this.pendingToolCalls = [];
    }
  }

  async selectConversation(conversationId: string): Promise<void> {
    const isSwitching = conversationId !== this.activeConversationId;
    if (!isSwitching && this.isSending) return;
    this.conversationEpoch += 1;
    this.activeConversationId = conversationId;
    if (isSwitching) {
      this.messages = [];
    }
    this.lastToolExecutions = [];
    this.lastTokenUsage = null;
    this.errorMessage = null;
    this.restorePendingConfirmationFor(conversationId);
    await this.loadMessages(conversationId);
  }

  startNewConversation(): void {
    this.activeHistoryToken += 1;
    this.conversationEpoch += 1;
    this.activeConversationId = null;
    this.messages = [];
    this.lastToolExecutions = [];
    this.lastTokenUsage = null;
    this.awaitingConfirmation = false;
    this.confirmationPrompt = null;
    this.pendingToolCalls = [];
    this.isLoadingHistory = false;
    this.errorMessage = null;
  }

  async loadMessages(conversationId: string): Promise<void> {
    const token = ++this.activeHistoryToken;
    const epoch = this.sessionEpoch;
    this.isLoadingHistory = true;
    this.errorMessage = null;
    try {
      const items = await this.chatApi.listMessages(conversationId);
      runInAction(() => {
        if (token !== this.activeHistoryToken || epoch !== this.sessionEpoch) return;
        this.messages = items;
        this.isLoadingHistory = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeHistoryToken || epoch !== this.sessionEpoch) return;
        this.messages = [];
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load messages.";
        this.isLoadingHistory = false;
      });
    }
  }

  async sendMessage(text: string): Promise<boolean> {
    const trimmed = text.trim();
    if (!trimmed || this.isSending) {
      return false;
    }

    const wasNewConversation = this.activeConversationId === null;
    const sessionEpoch = this.sessionEpoch;
    const convEpoch = this.conversationEpoch;
    const targetConvId = this.activeConversationId;
    this.activeHistoryToken += 1;
    this.isLoadingHistory = false;
    this.isSending = true;
    this.errorMessage = null;

    const optimisticId = `local-${Date.now()}`;
    const optimisticUserMsg: ChatMessageItem = {
      id: optimisticId,
      conversation_id: targetConvId ?? "pending",
      role: "user",
      content: trimmed,
      created_at: new Date().toISOString(),
    };
    this.messages = [...this.messages, optimisticUserMsg];

    try {
      const res = await this.chatApi.sendMessage({
        message: trimmed,
        conversation_id: targetConvId,
      });
      runInAction(() => {
        if (sessionEpoch !== this.sessionEpoch) return;
        this.isSending = false;
        this.conversationsRefreshToken += 1;
        this.conversations = this.conversations.map((c) =>
          c.id === res.conversation_id
            ? { ...c, pending_confirmation: res.pending_tool_calls }
            : c,
        );
        if (convEpoch !== this.conversationEpoch) return;
        this.activeConversationId = res.conversation_id;
        this.lastToolExecutions = res.tool_executions;
        this.lastTokenUsage =
          typeof res.total_tokens === "number"
            ? {
                inputTokens: res.input_tokens ?? 0,
                outputTokens: res.output_tokens ?? 0,
                totalTokens: res.total_tokens,
                tokenBudget: res.token_budget ?? 12000,
              }
            : null;
        this.awaitingConfirmation = res.awaiting_confirmation;
        this.confirmationPrompt = res.confirmation_prompt;
        this.pendingToolCalls = res.pending_tool_calls;
        this.messages = [
          ...this.messages,
          {
            id: `resp-${res.agent_run_id}`,
            conversation_id: res.conversation_id,
            role: "assistant",
            content: res.response,
            created_at: new Date().toISOString(),
          },
        ];
        if (res.status === "failed") {
          this.errorMessage = res.response;
        }
      });
      if (sessionEpoch === this.sessionEpoch) {
        if (wasNewConversation || this.conversations.length === 0) {
          void this.refreshConversationsListOnly();
        }
        if (res.tool_executions.some((t) => t.status === "succeeded")) {
          this.onMutationCallback?.();
        }
      }
      return sessionEpoch === this.sessionEpoch;
    } catch (error) {
      runInAction(() => {
        if (sessionEpoch !== this.sessionEpoch) return;
        this.isSending = false;
        if (convEpoch !== this.conversationEpoch) return;
        this.messages = this.messages.filter((m) => m.id !== optimisticId);
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to reach AI assistant.";
      });
      return false;
    }
  }

  async confirmPendingAction(approved: boolean): Promise<void> {
    if (!this.awaitingConfirmation || this.isSending) return;
    const sessionEpoch = this.sessionEpoch;
    const convEpoch = this.conversationEpoch;
    const targetConvId = this.activeConversationId;
    const callsToConfirm = [...this.pendingToolCalls];
    this.activeHistoryToken += 1;
    this.isLoadingHistory = false;
    this.isSending = true;
    this.errorMessage = null;
    const actionLabel = approved ? "Confirmed" : "Cancelled";
    const optimisticId = `local-confirm-${Date.now()}`;
    this.messages = [
      ...this.messages,
      {
        id: optimisticId,
        conversation_id: targetConvId ?? "pending",
        role: "user",
        content: actionLabel,
        created_at: new Date().toISOString(),
      },
    ];

    try {
      const res = await this.chatApi.sendMessage({
        message: actionLabel,
        conversation_id: targetConvId,
        confirmed_action: approved,
        pending_tool_calls: callsToConfirm,
      });
      runInAction(() => {
        if (sessionEpoch !== this.sessionEpoch) return;
        this.isSending = false;
        this.conversationsRefreshToken += 1;
        this.conversations = this.conversations.map((c) =>
          c.id === res.conversation_id
            ? { ...c, pending_confirmation: res.pending_tool_calls }
            : c,
        );
        if (convEpoch !== this.conversationEpoch) return;
        this.awaitingConfirmation = res.awaiting_confirmation;
        this.confirmationPrompt = res.confirmation_prompt;
        this.pendingToolCalls = res.pending_tool_calls;
        this.lastToolExecutions = res.tool_executions;
        this.lastTokenUsage =
          typeof res.total_tokens === "number"
            ? {
                inputTokens: res.input_tokens ?? 0,
                outputTokens: res.output_tokens ?? 0,
                totalTokens: res.total_tokens,
                tokenBudget: res.token_budget ?? 12000,
              }
            : null;
        this.messages = [
          ...this.messages,
          {
            id: `resp-${res.agent_run_id}`,
            conversation_id: res.conversation_id,
            role: "assistant",
            content: res.response,
            created_at: new Date().toISOString(),
          },
        ];
        if (res.status === "failed") {
          this.errorMessage = res.response;
        }
      });
      if (sessionEpoch === this.sessionEpoch) {
        void this.refreshConversationsListOnly();
        if (res.tool_executions.some((t) => t.status === "succeeded")) {
          this.onMutationCallback?.();
        }
      }
    } catch (error) {
      runInAction(() => {
        if (sessionEpoch !== this.sessionEpoch) return;
        this.isSending = false;
        if (convEpoch !== this.conversationEpoch) return;
        this.messages = this.messages.filter((m) => m.id !== optimisticId);
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to submit confirmation.";
      });
    }
  }

  private async refreshConversationsListOnly(): Promise<void> {
    const epoch = this.sessionEpoch;
    const token = ++this.conversationsRefreshToken;
    try {
      const list = await this.chatApi.listConversations();
      runInAction(() => {
        if (epoch !== this.sessionEpoch || token !== this.conversationsRefreshToken) {
          return;
        }
        this.conversations = list;
      });
    } catch {
      // Non-blocking refresh
    }
  }

  reset(): void {
    this.sessionEpoch += 1;
    this.conversationEpoch += 1;
    this.activeHistoryToken += 1;
    this.conversationsRefreshToken += 1;
    this.conversations = [];
    this.activeConversationId = null;
    this.messages = [];
    this.lastToolExecutions = [];
    this.lastTokenUsage = null;
    this.awaitingConfirmation = false;
    this.confirmationPrompt = null;
    this.pendingToolCalls = [];
    this.isLoadingHistory = false;
    this.isSending = false;
    this.errorMessage = null;
  }
}
