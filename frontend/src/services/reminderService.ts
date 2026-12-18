import type { Reminder, ReminderStatus } from "../types/domain";
import { apiClient, type ApiClient } from "./apiClient";

export class ReminderService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  listReminders(status?: ReminderStatus): Promise<Reminder[]> {
    const qs = status ? `?status=${encodeURIComponent(status)}` : "";
    return this.client.request<Reminder[]>(`/api/v1/reminders${qs}`);
  }

  createReminder(payload: {
    title: string;
    scheduled_at: string;
    task_id?: string | null;
  }): Promise<Reminder> {
    return this.client.request<Reminder>("/api/v1/reminders", {
      method: "POST",
      body: payload,
    });
  }

  updateReminder(
    reminderId: string,
    payload: { title?: string; scheduled_at: string },
  ): Promise<Reminder> {
    return this.client.request<Reminder>(`/api/v1/reminders/${reminderId}`, {
      method: "PATCH",
      body: payload,
    });
  }

  cancelReminder(reminderId: string): Promise<Reminder> {
    return this.client.request<Reminder>(`/api/v1/reminders/${reminderId}/cancel`, {
      method: "POST",
    });
  }
}

export const reminderService = new ReminderService();
