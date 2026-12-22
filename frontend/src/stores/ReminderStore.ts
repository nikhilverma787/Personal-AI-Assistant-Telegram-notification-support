import { makeAutoObservable, runInAction } from "mobx";
import { ReminderService, reminderService } from "../services/reminderService";
import type { Reminder } from "../types/domain";

export class ReminderStore {
  reminders: Reminder[] = [];
  isLoading = false;
  isSubmitting = false;
  errorMessage: string | null = null;
  successMessage: string | null = null;
  private activeToken = 0;
  private readonly reminderApi: ReminderService;

  constructor(reminderApi: ReminderService = reminderService) {
    this.reminderApi = reminderApi;
    makeAutoObservable(this, {}, { autoBind: true });
  }

  get scheduledReminders(): Reminder[] {
    return this.reminders.filter((r) => r.status === "scheduled");
  }

  async loadReminders(): Promise<void> {
    const token = ++this.activeToken;
    this.isLoading = true;
    this.errorMessage = null;
    try {
      const items = await this.reminderApi.listReminders();
      runInAction(() => {
        if (token !== this.activeToken) return;
        this.reminders = items;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeToken) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load reminders.";
        this.isLoading = false;
      });
    }
  }

  async createReminder(payload: {
    title: string;
    scheduled_at: string;
    task_id?: string | null;
  }): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const created = await this.reminderApi.createReminder(payload);
      runInAction(() => {
        this.reminders = [...this.reminders, created];
        this.successMessage = `Reminder "${created.title}" scheduled.`;
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to schedule reminder.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async updateReminder(
    reminderId: string,
    payload: { title?: string; scheduled_at: string },
  ): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const updated = await this.reminderApi.updateReminder(reminderId, payload);
      runInAction(() => {
        this.reminders = this.reminders.map((r) => (r.id === reminderId ? updated : r));
        this.successMessage = `Reminder "${updated.title}" updated.`;
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to update reminder.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async cancelReminder(reminderId: string): Promise<boolean> {
    if (this.isSubmitting) return false;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const updated = await this.reminderApi.cancelReminder(reminderId);
      runInAction(() => {
        this.reminders = this.reminders.map((r) => (r.id === reminderId ? updated : r));
        this.successMessage = `Reminder "${updated.title}" cancelled.`;
        this.isSubmitting = false;
      });
      return true;
    } catch (error) {
      runInAction(() => {
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to cancel reminder.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  reset(): void {
    this.activeToken += 1;
    this.reminders = [];
    this.isLoading = false;
    this.isSubmitting = false;
    this.errorMessage = null;
    this.successMessage = null;
  }
}
