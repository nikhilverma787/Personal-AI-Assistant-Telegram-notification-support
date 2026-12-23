import { observer } from "mobx-react-lite";
import { useEffect } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useStores } from "../hooks/useStores";

export const ProtectedRoute = observer(function ProtectedRoute() {
  const { authStore } = useStores();
  const location = useLocation();

  useEffect(() => {
    void authStore.initialize();
  }, [authStore]);

  if (!authStore.isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (!authStore.user) {
    if (authStore.errorMessage && !authStore.isLoading) {
      return (
        <div
          role="alert"
          className="space-y-3 rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800"
        >
          <p>{authStore.errorMessage}</p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => void authStore.initialize()}
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              Retry
            </button>
            <button
              type="button"
              onClick={() => authStore.logout()}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Sign out
            </button>
          </div>
        </div>
      );
    }

    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
        Loading your workspace...
      </div>
    );
  }

  return <Outlet />;
});
