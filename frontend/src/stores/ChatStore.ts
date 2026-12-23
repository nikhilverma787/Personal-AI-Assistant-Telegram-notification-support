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
  private readonly chatApi: ChatService;

  constructor(chatApi: ChatService = chatService) {
    this.chatApi = chatApi;
    makeAutoObservable(this, {}, { autoBind: true });
  }

  async loadConversations(): Promise<void> {
    const token = ++this.activeHistoryToken;
    this.isLoadingHistory = true;
    this.errorMessage = null;
    try {
      const list = await this.chatApi.listConversations();
      runInAction(() => {
        if (token !== this.activeHistoryToken) return;
        this.conversations = list;
        if (!this.activeConversationId && list.length > 0) {
          this.activeConversationId = list[0].id;
        }
        this.isLoadingHistory = false;
      });
      if (this.activeConversationId) {
        await this.loadMessages(this.activeConversationId);
      }
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeHistoryToken) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load conversations.";
        this.isLoadingHistory = false;
      });
    }
  }

  async selectConversation(conversationId: string): Promise<void> {
    this.activeConversationId = conversationId;
    this.awaitingConfirmation = false;
    this.confirmationPrompt = null;
    this.pendingToolCalls = [];
    await this.loadMessages(conversationId);
  }

  startNewConversation(): void {
    this.activeConversationId = null;
    this.messages = [];
    this.lastToolExecutions = [];
    this.lastTokenUsage = null;
    this.awaitingConfirmation = false;
    this.confirmationPrompt = null;
    this.pendingToolCalls = [];
    this.errorMessage = null;
  }

  async loadMessages(conversationId: string): Promise<void> {
    const token = ++this.activeHistoryToken;
    this.isLoadingHistory = true;
    try {
      const items = await this.chatApi.listMessages(conversationId);
      runInAction(() => {
        if (token !== this.activeHistoryToken) return;
        this.messages = items;
        this.isLoadingHistory = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeHistoryToken) return;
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

    this.isSending = true;
    this.errorMessage = null;

    const optimisticUserMsg: ChatMessageItem = {
      id: `local-${Date.now()}`,
      conversation_id: this.activeConversationId ?? "pending",
      role: "user",
      content: trimmed,
      created_at: new Date().toISOString(),
    };
    this.messages = [...this.messages, optimisticUserMsg];

    try {
      const res = await this.chatApi.sendMessage({
        message: trimmed,
        conversation_id: this.activeConversationId,
      });
      runInAction(() => {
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
        this.isSending = false;
      });
      void this.refreshConversationsListOnly();
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to reach AI assistant.";
        this.isSending = false;
      });
      return false;
    }
  }

  async confirmPendingAction(approved: boolean): Promise<void> {
    if (!this.awaitingConfirmation || this.isSending) return;
    this.isSending = true;
    this.errorMessage = null;

    try {
      const res = await this.chatApi.sendMessage({
        message: approved ? "Confirmed" : "Cancelled",
        conversation_id: this.activeConversationId,
        confirmed_action: approved,
        pending_tool_calls: this.pendingToolCalls,
      });
      runInAction(() => {
        this.awaitingConfirmation = false;
        this.confirmationPrompt = null;
        this.pendingToolCalls = [];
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
        this.isSending = false;
      });
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to submit confirmation.";
        this.isSending = false;
      });
    }
  }

  private async refreshConversationsListOnly(): Promise<void> {
    try {
      const list = await this.chatApi.listConversations();
      runInAction(() => {
        this.conversations = list;
      });
    } catch {
      // Non-blocking refresh
    }
  }

  reset(): void {
    this.activeHistoryToken += 1;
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
