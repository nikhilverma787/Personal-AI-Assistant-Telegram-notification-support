export type TaskStatus = "pending" | "in_progress" | "completed" | "cancelled";
export type TaskPriority = "low" | "medium" | "high" | "urgent";

export interface User {
  id: string;
  email: string;
  display_name: string;
  telegram_id: number | null;
  timezone: string;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Task {
  id: string;
  user_id: string;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  due_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export type ReminderStatus =
  | "scheduled"
  | "processing"
  | "delivered"
  | "retryable_failure"
  | "permanent_failure"
  | "cancelled";

export interface Reminder {
  id: string;
  user_id: string;
  task_id: string | null;
  title: string;
  scheduled_at: string;
  status: ReminderStatus;
  claimed_at: string | null;
  delivered_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DashboardSummary {
  tasks_total: number;
  tasks_pending: number;
  tasks_in_progress: number;
  tasks_completed: number;
  reminders_scheduled: number;
  reminders_delivered: number;
  reminders_failed: number;
}

export interface ToolExecution {
  id?: string | null;
  tool_name: string;
  status: string;
  duration_ms: number;
  error_code?: string | null;
  created_at?: string | null;
}

export interface PendingToolCall {
  id: string;
  name: string;
  arguments: Record<string, unknown>;
}

export interface ChatResponse {
  conversation_id: string;
  agent_run_id: string;
  response: string;
  intent: string;
  status: string;
  awaiting_confirmation: boolean;
  confirmation_prompt: string | null;
  pending_tool_calls: PendingToolCall[];
  tool_executions: ToolExecution[];
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
  token_budget?: number;
}

export interface Conversation {
  id: string;
  channel: "web" | "telegram";
  title: string;
  pending_confirmation?: PendingToolCall[];
  created_at: string;
}

export interface ChatMessageItem {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "tool" | "system";
  content: string;
  created_at: string;
}

export interface AgentRun {
  id: string;
  conversation_id: string;
  provider: string;
  model: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  error_code: string | null;
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
  token_budget?: number;
  tool_executions: ToolExecution[];
}

export interface MemoryItem {
  id: string;
  user_id: string;
  category: string;
  content: string;
  consent_metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface TelegramLinkCode {
  code: string;
  expires_at: string;
}

export interface KnowledgeDocument {
  id: string;
  user_id: string;
  title: string;
  source_type: string;
  chunk_count: number;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeSearchHit {
  chunk_id: string;
  document_id: string;
  document_title: string;
  chunk_index: number;
  content: string;
  score: number;
  match_type: string;
}
