import type {
  AgentRun,
  ChatMessageItem,
  ChatResponse,
  Conversation,
  PendingToolCall,
} from "../types/domain";
import { apiClient, type ApiClient } from "./apiClient";

export class ChatService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  sendMessage(payload: {
    message: string;
    conversation_id?: string | null;
    confirmed_action?: boolean | null;
    pending_tool_calls?: PendingToolCall[];
  }): Promise<ChatResponse> {
    return this.client.request<ChatResponse>("/api/v1/chat", {
      method: "POST",
      body: payload,
    });
  }

  listConversations(): Promise<Conversation[]> {
    return this.client.request<Conversation[]>("/api/v1/chat/conversations");
  }

  listMessages(conversationId: string): Promise<ChatMessageItem[]> {
    return this.client.request<ChatMessageItem[]>(
      `/api/v1/chat/conversations/${conversationId}/messages`,
    );
  }
}

export class AgentActivityService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  listAgentRuns(): Promise<AgentRun[]> {
    return this.client.request<AgentRun[]>("/api/v1/agent-runs");
  }
}

export const chatService = new ChatService();
export const agentActivityService = new AgentActivityService();
