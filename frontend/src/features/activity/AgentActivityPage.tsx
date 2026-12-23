import { observer } from "mobx-react-lite";
import { useEffect } from "react";
import { StatusBadge } from "../../components/StatusBadge";
import { useStores } from "../../hooks/useStores";
import { formatDateTimeInTimezone } from "../../utils/datetime";

export const AgentActivityPage = observer(function AgentActivityPage() {
  const { agentActivityStore, authStore } = useStores();

  useEffect(() => {
    void agentActivityStore.loadRuns();
  }, [agentActivityStore]);

  return (
    <section aria-labelledby="activity-heading" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 id="activity-heading" className="text-2xl font-semibold text-slate-900">
            Agent Execution Activity
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Audit trail of LangGraph runs, AI providers, and validated tool executions.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void agentActivityStore.loadRuns()}
          disabled={agentActivityStore.isLoading}
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      {agentActivityStore.errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
        >
          {agentActivityStore.errorMessage}
        </div>
      ) : null}

      {agentActivityStore.isLoading && agentActivityStore.runs.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading agent runs...
        </div>
      ) : agentActivityStore.runs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600">
          No agent runs recorded yet. Start a conversation in Assistant Chat.
        </div>
      ) : (
        <ul className="space-y-3">
          {agentActivityStore.runs.map((run) => (
            <li
              key={run.id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900">
                    {run.provider} / {run.model}
                  </span>
                  <StatusBadge
                    label={run.status}
                    variant={
                      run.status === "completed"
                        ? "success"
                        : run.status === "failed"
                          ? "error"
                          : "warning"
                    }
                  />
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                  {typeof run.total_tokens === "number" ? (
                    <span
                      data-testid="run-token-usage"
                      className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 font-medium text-slate-700"
                    >
                      {run.total_tokens.toLocaleString()} /{" "}
                      {(run.token_budget ?? 12000).toLocaleString()} tokens
                    </span>
                  ) : null}
                  <span>
                    {formatDateTimeInTimezone(run.started_at, authStore.userTimezone)}
                  </span>
                </div>
              </div>

              {run.tool_executions.length > 0 ? (
                <div className="mt-3 flex flex-wrap gap-2">
                  {run.tool_executions.map((tool, idx) => (
                    <StatusBadge
                      key={tool.id ?? `${run.id}-${idx}`}
                      label={`${tool.tool_name} · ${tool.status} (${tool.duration_ms}ms)`}
                      variant={tool.status === "succeeded" ? "success" : "error"}
                    />
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-xs text-slate-500">No tool calls executed.</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
});
