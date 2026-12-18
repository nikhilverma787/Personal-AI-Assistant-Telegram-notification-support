import type { Task, TaskPriority, TaskStatus } from "../types/domain";
import { apiClient, type ApiClient } from "./apiClient";

export interface TaskFilterParams {
  status?: TaskStatus;
  priority?: TaskPriority;
  search?: string;
}

export class TaskService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  listTasks(params: TaskFilterParams = {}): Promise<Task[]> {
    const query = new URLSearchParams();
    if (params.status) query.set("status", params.status);
    if (params.priority) query.set("priority", params.priority);
    if (params.search?.trim()) query.set("search", params.search.trim());
    const qs = query.toString();
    return this.client.request<Task[]>(`/api/v1/tasks${qs ? `?${qs}` : ""}`);
  }

  createTask(payload: {
    title: string;
    description?: string;
    priority: TaskPriority;
    due_at?: string | null;
  }): Promise<Task> {
    return this.client.request<Task>("/api/v1/tasks", {
      method: "POST",
      body: payload,
    });
  }

  updateTask(
    taskId: string,
    payload: {
      title?: string;
      description?: string;
      status?: TaskStatus;
      priority?: TaskPriority;
      due_at?: string | null;
      clear_due_at?: boolean;
    },
  ): Promise<Task> {
    return this.client.request<Task>(`/api/v1/tasks/${taskId}`, {
      method: "PATCH",
      body: payload,
    });
  }

  completeTask(taskId: string): Promise<Task> {
    return this.client.request<Task>(`/api/v1/tasks/${taskId}/complete`, {
      method: "POST",
    });
  }

  deleteTask(taskId: string): Promise<void> {
    return this.client.request<void>(`/api/v1/tasks/${taskId}`, {
      method: "DELETE",
    });
  }
}

export const taskService = new TaskService();
