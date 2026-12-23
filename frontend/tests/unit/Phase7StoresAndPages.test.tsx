import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { StoreProvider } from "../../src/app/StoreContext";
import { PageShell } from "../../src/components/PageShell";
import { AgentActivityPage } from "../../src/features/activity/AgentActivityPage";
import { KnowledgePage } from "../../src/features/knowledge/KnowledgePage";
import { RemindersPage } from "../../src/features/reminders/RemindersPage";
import type { AgentActivityService, ChatService } from "../../src/services/chatService";
import type { KnowledgeService } from "../../src/services/knowledgeService";
import type { ReminderService } from "../../src/services/reminderService";
import type { TaskService } from "../../src/services/taskService";
import { AgentActivityStore } from "../../src/stores/AgentActivityStore";
import { ChatStore } from "../../src/stores/ChatStore";
import { KnowledgeStore } from "../../src/stores/KnowledgeStore";
import { ReminderStore } from "../../src/stores/ReminderStore";
import { RootStore } from "../../src/stores/RootStore";
import { TaskStore } from "../../src/stores/TaskStore";
import type { Task } from "../../src/types/domain";
import {
  formatDateTimeInTimezone,
  toLocalDateTimeInputValue,
  toUtcIsoFromLocalInput,
} from "../../src/utils/datetime";

describe("MobX Stores and Phase 7 UI", () => {
  it("TaskStore filters tasks by status, priority, and search query", () => {
    const store = new TaskStore();
    const base: Omit<Task, "id" | "title" | "status" | "priority"> = {
      user_id: "u1",
      description: "",
      due_at: null,
      completed_at: null,
      created_at: "2026-12-17T00:00:00Z",
      updated_at: "2026-12-17T00:00:00Z",
    };
    store.tasks = [
      { ...base, id: "1", title: "Buy milk", status: "pending", priority: "low" },
      { ...base, id: "2", title: "Deploy API", status: "completed", priority: "high" },
      { ...base, id: "3", title: "Audit security", status: "pending", priority: "high" },
    ];

    store.setStatusFilter("pending");
    store.setPriorityFilter("high");
    expect(store.filteredTasks.map((t) => t.id)).toEqual(["3"]);

    store.setStatusFilter("all");
    store.setPriorityFilter("all");
    store.setSearchQuery("deploy");
    expect(store.filteredTasks.map((t) => t.id)).toEqual(["2"]);
  });

  it("TaskStore prevents duplicate task creation while submitting", async () => {
    let resolveCreate!: (task: Task) => void;
    const createTask = vi.fn().mockImplementation(
      () =>
        new Promise<Task>((resolve) => {
          resolveCreate = resolve;
        }),
    );
    const store = new TaskStore({
      createTask,
      listTasks: vi.fn().mockResolvedValue([]),
    } as unknown as TaskService);

    const first = store.createTask({ title: "One", priority: "medium" });
    const second = store.createTask({ title: "One", priority: "medium" });
    expect(createTask).toHaveBeenCalledTimes(1);

    resolveCreate({
      id: "t1",
      user_id: "u1",
      title: "One",
      description: "",
      status: "pending",
      priority: "medium",
      due_at: null,
      completed_at: null,
      created_at: "2026-12-17T00:00:00Z",
      updated_at: "2026-12-17T00:00:00Z",
    });

    expect(await first).toBe(true);
    expect(await second).toBe(false);
  });

  it("ChatStore prevents duplicate message submissions and records tool activity", async () => {
    let resolveSend!: (value: unknown) => void;
    const sendMessage = vi.fn().mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSend = resolve;
        }),
    );
    const chatStore = new ChatStore({
      sendMessage,
      listConversations: vi.fn().mockResolvedValue([]),
      listMessages: vi.fn().mockResolvedValue([]),
    } as unknown as ChatService);

    const p1 = chatStore.sendMessage("list tasks");
    const p2 = chatStore.sendMessage("list tasks");
    expect(sendMessage).toHaveBeenCalledTimes(1);

    resolveSend({
      conversation_id: "c1",
      agent_run_id: "r1",
      response: "You have 0 tasks.",
      intent: "task",
      status: "completed",
      awaiting_confirmation: false,
      confirmation_prompt: null,
      pending_tool_calls: [],
      tool_executions: [{ tool_name: "list_tasks", status: "succeeded", duration_ms: 4 }],
    });

    expect(await p1).toBe(true);
    expect(await p2).toBe(false);
    expect(chatStore.lastToolExecutions[0].tool_name).toBe("list_tasks");
  });

  it("RemindersPage validates required scheduled time before calling API", async () => {
    const createReminder = vi.fn();
    const mockReminderApi = {
      listReminders: vi.fn().mockResolvedValue([]),
      createReminder,
    } as unknown as ReminderService;

    const rootStore = new RootStore({
      reminderStore: new ReminderStore(mockReminderApi),
    });

    render(
      <StoreProvider store={rootStore}>
        <MemoryRouter>
          <RemindersPage />
        </MemoryRouter>
      </StoreProvider>,
    );

    fireEvent.change(screen.getByLabelText(/reminder message/i), {
      target: { value: "Doctor appointment" },
    });
    fireEvent.click(screen.getByRole("button", { name: /schedule reminder/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Scheduled date and time are required.",
      );
    });
    expect(createReminder).not.toHaveBeenCalled();
  });

  it("formats timestamps according to the user's configured timezone", () => {
    const utcFormatted = formatDateTimeInTimezone("2026-12-20T10:00:00Z", "UTC");
    const istFormatted = formatDateTimeInTimezone("2026-12-20T10:00:00Z", "Asia/Kolkata");
    expect(utcFormatted).not.toEqual(istFormatted);
    expect(istFormatted).toMatch(/3:30|15:30/);
  });

  it("RootStore resets all user-scoped stores when logging out", () => {
    const rootStore = new RootStore();
    rootStore.dashboardStore.summary = {
      tasks_total: 4,
      tasks_pending: 2,
      tasks_in_progress: 1,
      tasks_completed: 1,
      reminders_scheduled: 1,
      reminders_delivered: 3,
      reminders_failed: 0,
    };
    rootStore.taskStore.tasks = [
      {
        id: "t1",
        user_id: "u1",
        title: "Sensitive task",
        description: "",
        status: "pending",
        priority: "high",
        due_at: null,
        completed_at: null,
        created_at: "2026-12-17T00:00:00Z",
        updated_at: "2026-12-17T00:00:00Z",
      },
    ];
    rootStore.chatStore.messages = [
      {
        id: "m1",
        conversation_id: "c1",
        role: "user",
        content: "Secret prompt",
        created_at: "2026-12-17T00:00:00Z",
      },
    ];
    rootStore.agentActivityStore.runs = [
      {
        id: "r1",
        conversation_id: "c1",
        provider: "gemini",
        model: "gemini-3.5-flash-lite",
        status: "completed",
        started_at: "2026-12-17T00:00:00Z",
        finished_at: "2026-12-17T00:00:01Z",
        error_code: null,
        tool_executions: [],
      },
    ];
    rootStore.settingsStore.memories = [
      {
        id: "mem1",
        user_id: "u1",
        category: "preference",
        content: "Prefers morning standups",
        consent_metadata: { consented: true },
        created_at: "2026-12-17T00:00:00Z",
        updated_at: "2026-12-17T00:00:00Z",
      },
    ];

    rootStore.authStore.logout();

    expect(rootStore.dashboardStore.summary).toBeNull();
    expect(rootStore.taskStore.tasks).toEqual([]);
    expect(rootStore.reminderStore.reminders).toEqual([]);
    expect(rootStore.chatStore.messages).toEqual([]);
    expect(rootStore.agentActivityStore.runs).toEqual([]);
    expect(rootStore.settingsStore.memories).toEqual([]);
  });

  it("PageShell renders sidebar navigation and AgentActivityPage shows token budget", async () => {
    const runItem = {
      id: "run-1",
      conversation_id: "c1",
      provider: "gemini",
      model: "gemini-3.5-flash-lite",
      status: "completed",
      started_at: "2026-12-17T09:00:00Z",
      finished_at: "2026-12-17T09:00:02Z",
      error_code: null,
      input_tokens: 90,
      output_tokens: 30,
      total_tokens: 120,
      token_budget: 12000,
      tool_executions: [],
    };
    const rootStore = new RootStore({
      agentActivityStore: new AgentActivityStore({
        listAgentRuns: vi.fn().mockResolvedValue([runItem]),
      } as unknown as AgentActivityService),
    });
    rootStore.authStore.token = "tok";
    rootStore.authStore.user = {
      id: "u1",
      email: "user@example.com",
      display_name: "Nikhil",
      telegram_id: 12345,
      timezone: "Asia/Kolkata",
      created_at: "2026-12-17T00:00:00Z",
    };

    render(
      <StoreProvider store={rootStore}>
        <MemoryRouter initialEntries={["/activity"]}>
          <PageShell>
            <AgentActivityPage />
          </PageShell>
        </MemoryRouter>
      </StoreProvider>,
    );

    expect(screen.getByRole("complementary")).toBeInTheDocument();
    expect(
      screen.getByRole("navigation", { name: /primary navigation/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/telegram linked/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId("run-token-usage")).toHaveTextContent(
        "120 / 12,000 tokens",
      );
    });
  });

  it("converts datetime-local inputs accurately in configured user timezone", () => {
    const utcIso = toUtcIsoFromLocalInput("2026-12-22T15:30", "Asia/Kolkata");
    expect(utcIso).toBe("2026-12-22T10:00:00.000Z");
    expect(toLocalDateTimeInputValue(utcIso, "Asia/Kolkata")).toBe("2026-12-22T15:30");
  });

  it("KnowledgePage ingests a note and displays hybrid RAG search results", async () => {
    const createdDoc = {
      id: "doc-1",
      user_id: "u1",
      title: "Ops Runbook",
      source_type: "note",
      chunk_count: 1,
      metadata: {},
      created_at: "2026-12-22T00:00:00Z",
      updated_at: "2026-12-22T00:00:00Z",
    };
    const mockKnowledgeApi = {
      listDocuments: vi.fn().mockResolvedValue([]),
      ingestDocument: vi.fn().mockResolvedValue(createdDoc),
      search: vi.fn().mockResolvedValue([
        {
          chunk_id: "c1",
          document_id: "doc-1",
          document_title: "Ops Runbook",
          chunk_index: 0,
          content: "Use port 5432 for session pooler.",
          score: 0.0328,
          match_type: "hybrid",
        },
      ]),
      deleteDocument: vi.fn().mockResolvedValue(undefined),
    } as unknown as KnowledgeService;

    const rootStore = new RootStore({
      knowledgeStore: new KnowledgeStore(mockKnowledgeApi),
    });

    render(
      <StoreProvider store={rootStore}>
        <MemoryRouter>
          <KnowledgePage />
        </MemoryRouter>
      </StoreProvider>,
    );

    fireEvent.change(screen.getByLabelText(/^title$/i), {
      target: { value: "Ops Runbook" },
    });
    fireEvent.change(screen.getByLabelText(/^content$/i), {
      target: { value: "Use port 5432 for session pooler." },
    });
    fireEvent.click(screen.getByRole("button", { name: /index note/i }));

    await waitFor(() => {
      expect(screen.getByText(/Indexed "Ops Runbook"/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/search knowledge base/i), {
      target: { value: "session pooler port" },
    });
    fireEvent.click(screen.getByRole("button", { name: /search rag/i }));

    await waitFor(() => {
      expect(screen.getByText(/Use port 5432 for session pooler\./i)).toBeInTheDocument();
    });
  });
});
