import { observer } from "mobx-react-lite";
import { useEffect, useState, type FormEvent } from "react";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { StatusBadge } from "../../components/StatusBadge";
import { useStores } from "../../hooks/useStores";
import type { Reminder, ReminderStatus } from "../../types/domain";
import {
  formatDateTimeInTimezone,
  toLocalDateTimeInputValue,
  toUtcIsoFromLocalInput,
} from "../../utils/datetime";

export const RemindersPage = observer(function RemindersPage() {
  const { reminderStore, authStore } = useStores();

  const [title, setTitle] = useState("");
  const [scheduledLocal, setScheduledLocal] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const [editing, setEditing] = useState<Reminder | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editScheduledLocal, setEditScheduledLocal] = useState("");
  const [reminderToCancel, setReminderToCancel] = useState<Reminder | null>(null);

  useEffect(() => {
    reminderStore.clearFeedback();
    void reminderStore.loadReminders();
  }, [reminderStore]);

  useEffect(() => {
    if (!editing) return;
    const latest = reminderStore.reminders.find((r) => r.id === editing.id);
    if (
      !latest ||
      (latest.status !== "scheduled" && latest.status !== "retryable_failure")
    ) {
      setEditing(null);
    }
  }, [editing, reminderStore.reminders]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!title.trim()) {
      setFormError("Reminder message is required.");
      return;
    }
    if (!scheduledLocal.trim()) {
      setFormError("Scheduled date and time are required.");
      return;
    }
    let scheduledUtcIso: string;
    try {
      scheduledUtcIso = toUtcIsoFromLocalInput(scheduledLocal, authStore.userTimezone);
    } catch (error) {
      setFormError(
        error instanceof Error ? error.message : "Please provide a valid date and time.",
      );
      return;
    }
    const ok = await reminderStore.createReminder({
      title: title.trim(),
      scheduled_at: scheduledUtcIso,
    });
    if (ok) {
      setTitle("");
      setScheduledLocal("");
    }
  };

  const applyQuickOffset = (minutesFromNow: number) => {
    setFormError(null);
    const target = new Date(Date.now() + minutesFromNow * 60_000).toISOString();
    setScheduledLocal(toLocalDateTimeInputValue(target, authStore.userTimezone));
  };

  const handleSaveEdit = async (event: FormEvent) => {
    event.preventDefault();
    if (!editing) return;
    setFormError(null);
    if (!editTitle.trim()) {
      setFormError("Reminder message is required.");
      return;
    }
    if (!editScheduledLocal.trim()) {
      setFormError("Scheduled date and time are required.");
      return;
    }
    let scheduledUtcIso: string;
    try {
      scheduledUtcIso = toUtcIsoFromLocalInput(
        editScheduledLocal,
        authStore.userTimezone,
      );
    } catch (error) {
      setFormError(
        error instanceof Error ? error.message : "Please provide a valid date and time.",
      );
      return;
    }
    const ok = await reminderStore.updateReminder(editing.id, {
      title: editTitle.trim(),
      scheduled_at: scheduledUtcIso,
    });
    if (ok) {
      setEditing(null);
    }
  };

  const handleConfirmCancel = async () => {
    if (!reminderToCancel) return;
    const id = reminderToCancel.id;
    setFormError(null);
    setReminderToCancel(null);
    await reminderStore.cancelReminder(id);
  };

  return (
    <section aria-labelledby="reminders-heading" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 id="reminders-heading" className="text-2xl font-semibold text-slate-900">
            Reminders
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Schedule Telegram notifications. Displayed in your timezone (
            {authStore.userTimezone}).
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            aria-label="Filter reminders by status"
            value={reminderStore.statusFilter}
            onChange={(e) =>
              reminderStore.setStatusFilter(e.target.value as ReminderStatus | "all")
            }
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="all">All statuses</option>
            <option value="scheduled">Scheduled</option>
            <option value="delivered">Delivered</option>
            <option value="retryable_failure">Retrying</option>
            <option value="permanent_failure">Failed</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <button
            type="button"
            disabled={reminderStore.isLoading}
            onClick={() => void reminderStore.loadReminders()}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            {reminderStore.isLoading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </div>

      {formError || reminderStore.errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
        >
          {formError || reminderStore.errorMessage}
        </div>
      ) : null}

      {!formError && !reminderStore.errorMessage && reminderStore.successMessage ? (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
        >
          {reminderStore.successMessage}
        </div>
      ) : null}

      <form
        noValidate
        onSubmit={(e) => void handleCreate(e)}
        className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:grid-cols-3"
      >
        <div>
          <label
            htmlFor="reminder-title"
            className="block text-sm font-medium text-slate-700"
          >
            Reminder message
          </label>
          <input
            id="reminder-title"
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Join standup call"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
          />
        </div>
        <div>
          <label
            htmlFor="reminder-time"
            className="block text-sm font-medium text-slate-700"
          >
            Scheduled time
          </label>
          <input
            id="reminder-time"
            type="datetime-local"
            required
            value={scheduledLocal}
            onChange={(e) => setScheduledLocal(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
          />
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {[
              { label: "+2 min", mins: 2 },
              { label: "+15 min", mins: 15 },
              { label: "+1 hr", mins: 60 },
            ].map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => applyQuickOffset(preset.mins)}
                className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-600 hover:bg-slate-100"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={reminderStore.isSubmitting}
            className="w-full rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {reminderStore.isSubmitting ? "Scheduling..." : "Schedule reminder"}
          </button>
        </div>
      </form>

      {reminderStore.isLoading && reminderStore.reminders.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading reminders...
        </div>
      ) : reminderStore.filteredReminders.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600">
          No reminders match your filter.
        </div>
      ) : (
        <ul className="space-y-3">
          {reminderStore.filteredReminders.map((rem) => (
            <li
              key={rem.id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
            >
              {editing?.id === rem.id ? (
                <form
                  noValidate
                  onSubmit={(e) => void handleSaveEdit(e)}
                  className="flex flex-wrap items-center gap-3"
                >
                  <input
                    aria-label="Edit reminder title"
                    type="text"
                    required
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    className="min-w-48 flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                  />
                  <input
                    aria-label="New scheduled time"
                    type="datetime-local"
                    required
                    value={editScheduledLocal}
                    onChange={(e) => setEditScheduledLocal(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                  />
                  <button
                    type="submit"
                    disabled={reminderStore.isSubmitting}
                    className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-60"
                  >
                    Save schedule
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setFormError(null);
                      setEditing(null);
                    }}
                    className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
                  >
                    Cancel edit
                  </button>
                </form>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <h3 className="text-base font-medium text-slate-900">
                        {rem.title}
                      </h3>
                      <StatusBadge
                        label={rem.status}
                        variant={
                          rem.status === "delivered"
                            ? "success"
                            : rem.status === "cancelled" ||
                                rem.status === "permanent_failure"
                              ? "error"
                              : "neutral"
                        }
                      />
                    </div>
                    <p className="text-xs text-slate-500">
                      Scheduled:{" "}
                      {formatDateTimeInTimezone(rem.scheduled_at, authStore.userTimezone)}
                    </p>
                  </div>

                  {rem.status === "scheduled" || rem.status === "retryable_failure" ? (
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={reminderStore.isSubmitting}
                        onClick={() => {
                          setFormError(null);
                          setEditing(rem);
                          setEditTitle(rem.title);
                          setEditScheduledLocal(
                            toLocalDateTimeInputValue(
                              rem.scheduled_at,
                              authStore.userTimezone,
                            ),
                          );
                        }}
                        className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
                      >
                        Edit time
                      </button>
                      <button
                        type="button"
                        disabled={reminderStore.isSubmitting}
                        onClick={() => setReminderToCancel(rem)}
                        className="rounded-md border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-60"
                      >
                        Cancel reminder
                      </button>
                    </div>
                  ) : null}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      <ConfirmDialog
        open={reminderToCancel !== null}
        title="Cancel reminder"
        description={
          reminderToCancel ? `Cancel scheduled reminder "${reminderToCancel.title}"?` : ""
        }
        confirmLabel="Confirm cancel"
        isBusy={reminderStore.isSubmitting}
        onConfirm={() => void handleConfirmCancel()}
        onCancel={() => setReminderToCancel(null)}
      />
    </section>
  );
});
