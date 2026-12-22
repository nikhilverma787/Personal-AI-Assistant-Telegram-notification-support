import { makeAutoObservable, runInAction } from "mobx";
import { TaskService, taskService } from "../services/taskService";
import type { Task, TaskPriority, TaskStatus } from "../types/domain";

export class TaskStore {
  tasks: Task[] = [];
  statusFilter: TaskStatus | "all" = "all";
  priorityFilter: TaskPriority | "all" = "all";
  searchQuery = "";
  isLoading = false;
  isSubmitting = false;
  errorMessage: string | null = null;
  successMessage: string | null = null;
  private activeToken = 0;
  private readonly taskApi: TaskService;

  constructor(taskApi: TaskService = taskService) {
    this.taskApi = taskApi;
    makeAutoObservable(this, {}, { autoBind: true });
  }

  get filteredTasks(): Task[] {
    const query = this.searchQuery.trim().toLowerCase();
    return this.tasks.filter((task) => {
      if (this.statusFilter !== "all" && task.status !== this.statusFilter) {
        return false;
      }
      if (this.priorityFilter !== "all" && task.priority !== this.priorityFilter) {
        return false;
      }
      if (
        query &&
        !task.title.toLowerCase().includes(query) &&
        !task.description.toLowerCase().includes(query)
      ) {
        return false;
      }
      return true;
    });
  }

  setStatusFilter(status: TaskStatus | "all"): void {
    this.statusFilter = status;
  }

  setPriorityFilter(priority: TaskPriority | "all"): void {
    this.priorityFilter = priority;
  }

  setSearchQuery(query: string): void {
    this.searchQuery = query;
  }

  clearFeedback(): void {
    this.errorMessage = null;
    this.successMessage = null;
  }

  async loadTasks(): Promise<void> {
    const token = ++this.activeToken;
    this.isLoading = true;
    this.errorMessage = null;
    try {
      const items = await this.taskApi.listTasks();
      runInAction(() => {
        if (token !== this.activeToken) return;
        this.tasks = items;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeToken) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load tasks.";
        this.isLoading = false;
      });
    }
  }

  async createTask(payload: {
    title: string;
    description?: string;
    priority: TaskPriority;
    due_at?: string | null;
  }): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const created = await this.taskApi.createTask(payload);
      runInAction(() => {
        this.tasks = [created, ...this.tasks];
        this.successMessage = `Task "${created.title}" created.`;
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to create task.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async updateTask(
    taskId: string,
    payload: {
      title?: string;
      description?: string;
      status?: TaskStatus;
      priority?: TaskPriority;
      due_at?: string | null;
      clear_due_at?: boolean;
    },
  ): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const updated = await this.taskApi.updateTask(taskId, payload);
      runInAction(() => {
        this.tasks = this.tasks.map((t) => (t.id === taskId ? updated : t));
        this.successMessage = `Task "${updated.title}" updated.`;
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to update task.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async completeTask(taskId: string): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const updated = await this.taskApi.completeTask(taskId);
      runInAction(() => {
        this.tasks = this.tasks.map((t) => (t.id === taskId ? updated : t));
        this.successMessage = `Task "${updated.title}" marked completed.`;
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to complete task.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async deleteTask(taskId: string): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      await this.taskApi.deleteTask(taskId);
      runInAction(() => {
        this.tasks = this.tasks.filter((t) => t.id !== taskId);
        this.successMessage = "Task deleted.";
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to delete task.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  reset(): void {
    this.activeToken += 1;
    this.tasks = [];
    this.statusFilter = "all";
    this.priorityFilter = "all";
    this.searchQuery = "";
    this.isLoading = false;
    this.isSubmitting = false;
    this.errorMessage = null;
    this.successMessage = null;
  }
}
