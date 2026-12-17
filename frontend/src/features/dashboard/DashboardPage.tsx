import { observer } from "mobx-react-lite";
import { useEffect } from "react";
import { StatusBadge } from "../../components/StatusBadge";
import { useStores } from "../../hooks/useStores";

export const DashboardPage = observer(function DashboardPage() {
  const { appStatusStore } = useStores();

  useEffect(() => {
    void appStatusStore.refreshStatus();
  }, [appStatusStore]);

  return (
    <section aria-labelledby="dashboard-heading" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 id="dashboard-heading" className="text-2xl font-semibold text-slate-900">
            System Foundation
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Frontend shell, MobX state management, and backend health integration.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void appStatusStore.refreshStatus()}
          disabled={appStatusStore.isLoading}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {appStatusStore.isLoading ? "Checking..." : "Refresh Health"}
        </button>
      </div>

      {appStatusStore.errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        >
          {appStatusStore.errorMessage}
        </div>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium text-slate-700">API Liveness</h3>
            <StatusBadge
              label={appStatusStore.liveness?.status === "ok" ? "Online" : "Unknown"}
              variant={appStatusStore.liveness?.status === "ok" ? "success" : "neutral"}
            />
          </div>
          <p className="mt-3 text-xs text-slate-500">
            Service: {appStatusStore.liveness?.service ?? "Not loaded"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Environment: {appStatusStore.liveness?.environment ?? "Not loaded"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium text-slate-700">Database Readiness</h3>
            <StatusBadge
              label={
                appStatusStore.readiness?.checks.database === "ok"
                  ? "Connected"
                  : appStatusStore.readiness?.checks.database === "error"
                    ? "Unavailable"
                    : "Unknown"
              }
              variant={
                appStatusStore.readiness?.checks.database === "ok"
                  ? "success"
                  : appStatusStore.readiness?.checks.database === "error"
                    ? "error"
                    : "neutral"
              }
            />
          </div>
          <p className="mt-3 text-xs text-slate-500">
            Overall status: {appStatusStore.readiness?.status ?? "Pending"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium text-slate-700">MVP Readiness</h3>
            <StatusBadge
              label={appStatusStore.isBackendHealthy ? "Healthy" : "Standby"}
              variant={appStatusStore.isBackendHealthy ? "success" : "warning"}
            />
          </div>
          <p className="mt-3 text-xs text-slate-500">
            Phase 1 skeleton active. Task, reminder, and agent features follow in Phases
            2-7.
          </p>
        </div>
      </div>
    </section>
  );
});
