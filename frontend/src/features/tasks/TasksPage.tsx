import { observer } from "mobx-react-lite";
import { useEffect, useState, type FormEvent } from "react";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { StatusBadge } from "../../components/StatusBadge";
import { useStores } from "../../hooks/useStores";
import type { Task, TaskPriority, TaskStatus } from "../../types/domain";
import {
  formatDateTimeInTimezone,
  toLocalDateTimeInputValue,
  toUtcIsoFromLocalInput,
} from "../../utils/datetime";

export const TasksPage = observer(function TasksPage() {
  const { taskStore, authStore } = useStores();

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<TaskPriority>("medium");
  const [dueLocal, setDueLocal] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editPriority, setEditPriority] = useState<TaskPriority>("medium");
  const [editStatus, setEditStatus] = useState<TaskStatus>("pending");
  const [editDueLocal, setEditDueLocal] = useState("");

  const [taskToDelete, setTaskToDelete] = useState<Task | null>(null);

  useEffect(() => {
    taskStore.clearFeedback();
    void taskStore.loadTasks();
  }, [taskStore]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!title.trim()) {
      setFormError("Task title must not be empty.");
      return;
    }
    let dueUtcIso: string | null = null;
    if (dueLocal) {
      try {
        dueUtcIso = toUtcIsoFromLocalInput(dueLocal, authStore.userTimezone);
      } catch (error) {
        setFormError(
          error instanceof Error ? error.message : "Please provide a valid due date.",
        );
        return;
      }
    }
    const ok = await taskStore.createTask({
      title: title.trim(),
      description: description.trim(),
      priority,
      due_at: dueUtcIso,
    });
    if (ok) {
      setTitle("");
      setDescription("");
      setPriority("medium");
      setDueLocal("");
      setShowCreateForm(false);
    }
  };

  const startEdit = (task: Task) => {
    setFormError(null);
    setEditingTask(task);
    setEditTitle(task.title);
    setEditDescription(task.description);
    setEditPriority(task.priority);
    setEditStatus(task.status);
    setEditDueLocal(
      task.due_at ? toLocalDateTimeInputValue(task.due_at, authStore.userTimezone) : "",
    );
  };

  const handleUpdate = async (event: FormEvent) => {
    event.preventDefault();
    if (!editingTask) return;
    setFormError(null);
    if (!editTitle.trim()) {
      setFormError("Task title must not be empty.");
      return;
    }
    let dueUtcIso: string | null = null;
    if (editDueLocal) {
      try {
        dueUtcIso = toUtcIsoFromLocalInput(editDueLocal, authStore.userTimezone);
      } catch (error) {
        setFormError(
          error instanceof Error ? error.message : "Please provide a valid due date.",
        );
        return;
      }
    }
    const ok = await taskStore.updateTask(editingTask.id, {
      title: editTitle.trim(),
      description: editDescription.trim(),
      priority: editPriority,
      status: editStatus,
      due_at: dueUtcIso,
      clear_due_at: !editDueLocal && Boolean(editingTask.due_at),
    });
    if (ok) {
      setEditingTask(null);
    }
  };

  const handleConfirmDelete = async () => {
    if (!taskToDelete) return;
    const id = taskToDelete.id;
    setFormError(null);
    setTaskToDelete(null);
    await taskStore.deleteTask(id);
  };

  return (
    <section aria-labelledby="tasks-heading" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 id="tasks-heading" className="text-2xl font-semibold text-slate-900">
            Tasks
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Create, prioritize, filter, and complete tasks.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            taskStore.clearFeedback();
            setFormError(null);
            setShowCreateForm((prev) => !prev);
          }}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
        >
          {showCreateForm ? "Close form" : "Create task"}
        </button>
      </div>

      {formError || taskStore.errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
        >
          {formError || taskStore.errorMessage}
        </div>
      ) : null}

      {!formError && !taskStore.errorMessage && taskStore.successMessage ? (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
        >
          {taskStore.successMessage}
        </div>
      ) : null}

      {showCreateForm ? (
        <form
          onSubmit={(e) => void handleCreate(e)}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
        >
          <h3 className="text-base font-semibold text-slate-900">New task</h3>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label
                htmlFor="task-title"
                className="block text-sm font-medium text-slate-700"
              >
                Title
              </label>
              <input
                id="task-title"
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Prepare project documentation"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              />
            </div>
            <div className="sm:col-span-2">
              <label
                htmlFor="task-description"
                className="block text-sm font-medium text-slate-700"
              >
                Description
              </label>
              <textarea
                id="task-description"
                rows={2}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              />
            </div>
            <div>
              <label
                htmlFor="task-priority"
                className="block text-sm font-medium text-slate-700"
              >
                Priority
              </label>
              <select
                id="task-priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as TaskPriority)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </div>
            <div>
              <label
                htmlFor="task-due"
                className="block text-sm font-medium text-slate-700"
              >
                Due date
              </label>
              <input
                id="task-due"
                type="datetime-local"
                value={dueLocal}
                onChange={(e) => setDueLocal(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="submit"
              disabled={taskStore.isSubmitting}
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {taskStore.isSubmitting ? "Saving..." : "Save task"}
            </button>
          </div>
        </form>
      ) : null}

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <input
          type="search"
          aria-label="Search tasks"
          placeholder="Search tasks..."
          value={taskStore.searchQuery}
          onChange={(e) => taskStore.setSearchQuery(e.target.value)}
          className="min-w-48 flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-slate-900 focus:outline-none"
        />
        <select
          aria-label="Filter by status"
          value={taskStore.statusFilter}
          onChange={(e) =>
            taskStore.setStatusFilter(e.target.value as TaskStatus | "all")
          }
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All statuses</option>
          <option value="pending">Pending</option>
          <option value="in_progress">In progress</option>
          <option value="completed">Completed</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <select
          aria-label="Filter by priority"
          value={taskStore.priorityFilter}
          onChange={(e) =>
            taskStore.setPriorityFilter(e.target.value as TaskPriority | "all")
          }
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All priorities</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="urgent">Urgent</option>
        </select>
      </div>

      {taskStore.isLoading && taskStore.tasks.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading tasks...
        </div>
      ) : taskStore.filteredTasks.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600">
          No tasks match your current filters.
        </div>
      ) : (
        <ul className="space-y-3">
          {taskStore.filteredTasks.map((task) => (
            <li
              key={task.id}
              data-testid={`task-item-${task.id}`}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
            >
              {editingTask?.id === task.id ? (
                <form onSubmit={(e) => void handleUpdate(e)} className="space-y-3">
                  <div className="grid gap-3 sm:grid-cols-4">
                    <input
                      aria-label="Edit title"
                      type="text"
                      required
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm sm:col-span-2"
                    />
                    <select
                      aria-label="Edit priority"
                      value={editPriority}
                      onChange={(e) => setEditPriority(e.target.value as TaskPriority)}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                    >
                      <option value="low">Low</option>
                      <option value="medium">Medium</option>
                      <option value="high">High</option>
                      <option value="urgent">Urgent</option>
                    </select>
                    <select
                      aria-label="Edit status"
                      value={editStatus}
                      onChange={(e) => setEditStatus(e.target.value as TaskStatus)}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                    >
                      <option value="pending">Pending</option>
                      <option value="in_progress">In progress</option>
                      <option value="completed">Completed</option>
                      <option value="cancelled">Cancelled</option>
                    </select>
                    <input
                      aria-label="Edit description"
                      type="text"
                      placeholder="Description"
                      value={editDescription}
                      onChange={(e) => setEditDescription(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm sm:col-span-2"
                    />
                    <input
                      aria-label="Edit due date"
                      type="datetime-local"
                      value={editDueLocal}
                      onChange={(e) => setEditDueLocal(e.target.value)}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm sm:col-span-2"
                    />
                  </div>
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setFormError(null);
                        setEditingTask(null);
                      }}
                      className="rounded-md border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={taskStore.isSubmitting}
                      className="rounded-md bg-slate-900 px-3 py-1 text-xs font-medium text-white"
                    >
                      Update task
                    </button>
                  </div>
                </form>
              ) : (
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-medium text-slate-900">
                        {task.title}
                      </h3>
                      <StatusBadge
                        label={task.status}
                        variant={
                          task.status === "completed"
                            ? "success"
                            : task.status === "cancelled"
                              ? "error"
                              : "neutral"
                        }
                      />
                      <StatusBadge
                        label={task.priority}
                        variant={
                          task.priority === "urgent" || task.priority === "high"
                            ? "warning"
                            : "neutral"
                        }
                      />
                    </div>
                    {task.description ? (
                      <p className="text-sm text-slate-600">{task.description}</p>
                    ) : null}
                    <p className="text-xs text-slate-500">
                      Due: {formatDateTimeInTimezone(task.due_at, authStore.userTimezone)}
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {task.status !== "completed" && task.status !== "cancelled" ? (
                      <button
                        type="button"
                        onClick={() => {
                          setFormError(null);
                          void taskStore.completeTask(task.id);
                        }}
                        disabled={taskStore.isSubmitting}
                        className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                      >
                        Complete task
                      </button>
                    ) : null}
                    <button
                      type="button"
                      disabled={taskStore.isSubmitting}
                      onClick={() => startEdit(task)}
                      className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      disabled={taskStore.isSubmitting}
                      onClick={() => setTaskToDelete(task)}
                      className="rounded-md border border-rose-200 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-60"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      <ConfirmDialog
        open={taskToDelete !== null}
        title="Delete task"
        description={
          taskToDelete
            ? `Are you sure you want to permanently delete "${taskToDelete.title}"?`
            : ""
        }
        confirmLabel="Delete task"
        isBusy={taskStore.isSubmitting}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setTaskToDelete(null)}
      />
    </section>
  );
});
