import { observer } from "mobx-react-lite";
import { useEffect } from "react";
import { Link } from "react-router-dom";
import { StatusBadge } from "../../components/StatusBadge";
import { useStores } from "../../hooks/useStores";

export const DashboardPage = observer(function DashboardPage() {
  const { appStatusStore, dashboardStore } = useStores();

  const refreshAll = () => {
    void appStatusStore.refreshStatus();
    void dashboardStore.loadSummary();
  };

  useEffect(() => {
    void appStatusStore.refreshStatus();
    void dashboardStore.loadSummary();
  }, [appStatusStore, dashboardStore]);

  const summary = dashboardStore.summary;

  return (
    <section aria-labelledby="dashboard-heading" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 id="dashboard-heading" className="text-2xl font-semibold text-slate-900">
            Dashboard Overview
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Real-time task progress, scheduled reminders, and backend system readiness.
          </p>
        </div>
        <button
          type="button"
          onClick={refreshAll}
          disabled={appStatusStore.isLoading || dashboardStore.isLoading}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {appStatusStore.isLoading || dashboardStore.isLoading
            ? "Refreshing..."
            : "Refresh"}
        </button>
      </div>

      {dashboardStore.errorMessage ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        >
          <span>{dashboardStore.errorMessage}</span>
          <button
            type="button"
            onClick={() => void dashboardStore.loadSummary()}
            className="rounded-md bg-rose-700 px-3 py-1 text-xs font-medium text-white hover:bg-rose-800"
          >
            Retry
          </button>
        </div>
      ) : null}

      {appStatusStore.errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          Health check warning: {appStatusStore.errorMessage}
        </div>
      ) : null}

      {dashboardStore.isLoading && !summary ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-busy="true">
          {[1, 2, 3, 4].map((idx) => (
            <div
              key={idx}
              className="h-28 animate-pulse rounded-xl border border-slate-200 bg-white p-5"
            />
          ))}
        </div>
      ) : null}

      {summary ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Pending Tasks
            </p>
            <p
              data-testid="metric-tasks-pending"
              className="mt-2 text-3xl font-semibold text-slate-900"
            >
              {summary.tasks_pending}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {summary.tasks_in_progress} in progress · {summary.tasks_total} total
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Completed Tasks
            </p>
            <p
              data-testid="metric-tasks-completed"
              className="mt-2 text-3xl font-semibold text-emerald-700"
            >
              {summary.tasks_completed}
            </p>
            <Link
              to="/tasks"
              className="mt-1 inline-block text-xs font-medium text-slate-700 underline"
            >
              Manage tasks
            </Link>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Scheduled Reminders
            </p>
            <p
              data-testid="metric-reminders-scheduled"
              className="mt-2 text-3xl font-semibold text-slate-900"
            >
              {summary.reminders_scheduled}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {summary.reminders_delivered} delivered · {summary.reminders_failed} failed
            </p>
            <Link
              to="/reminders"
              className="mt-1 inline-block text-xs font-medium text-slate-700 underline"
            >
              Manage reminders
            </Link>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                System Health
              </p>
              <StatusBadge
                label={appStatusStore.isBackendHealthy ? "Healthy" : "Check"}
                variant={appStatusStore.isBackendHealthy ? "success" : "warning"}
              />
            </div>
            <p className="mt-2 text-sm font-medium text-slate-900">
              API: {appStatusStore.liveness?.status === "ok" ? "Online" : "Unknown"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              DB:{" "}
              {appStatusStore.readiness?.checks.database === "ok"
                ? "Connected"
                : "Pending"}
            </p>
          </div>
        </div>
      ) : null}

      {dashboardStore.isEmpty ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
          <h3 className="text-base font-semibold text-slate-900">
            Your workspace is empty
          </h3>
          <p className="mt-1 text-sm text-slate-600">
            Create your first task, schedule a reminder, or ask the AI assistant to get
            started.
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-3">
            <Link
              to="/tasks"
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              Go to Tasks
            </Link>
            <Link
              to="/assistant"
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Open Assistant
            </Link>
          </div>
        </div>
      ) : null}
    </section>
  );
});
