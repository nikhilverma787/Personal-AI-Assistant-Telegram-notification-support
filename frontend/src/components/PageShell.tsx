import { observer } from "mobx-react-lite";
import type { ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useStores } from "../hooks/useStores";

interface PageShellProps {
  children: ReactNode;
}

const NAV_ITEMS = [
  { to: "/", label: "Dashboard" },
  { to: "/tasks", label: "Tasks" },
  { to: "/reminders", label: "Reminders" },
  { to: "/assistant", label: "Assistant" },
  { to: "/activity", label: "Activity" },
  { to: "/settings", label: "Settings" },
];

export const PageShell = observer(function PageShell({ children }: PageShellProps) {
  const { authStore } = useStores();
  const navigate = useNavigate();

  const handleLogout = () => {
    authStore.logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-xs">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-sm font-semibold text-white">
              PA
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-sm font-semibold text-slate-900">
                  Personal AI Assistant
                </h1>
                {authStore.user ? (
                  authStore.user.telegram_id !== null ? (
                    <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
                      Telegram linked
                    </span>
                  ) : (
                    <Link
                      to="/settings"
                      className="inline-flex items-center rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800 hover:bg-amber-100"
                    >
                      Link Telegram
                    </Link>
                  )
                ) : null}
              </div>
              <p className="text-xs text-slate-500">
                {authStore.user
                  ? `${authStore.user.display_name || authStore.user.email} · ${authStore.userTimezone}`
                  : "Clean Architecture Workspace"}
              </p>
            </div>
          </div>

          {authStore.isAuthenticated ? (
            <div className="flex flex-wrap items-center gap-2">
              <nav aria-label="Primary navigation" className="flex flex-wrap gap-1">
                {NAV_ITEMS.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    className={({ isActive }) =>
                      `rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                        isActive
                          ? "bg-slate-900 text-white"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                      }`
                    }
                  >
                    {item.label}
                  </NavLink>
                ))}
              </nav>
              <button
                type="button"
                onClick={handleLogout}
                className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                Sign out
              </button>
            </div>
          ) : null}
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">{children}</main>
    </div>
  );
});
