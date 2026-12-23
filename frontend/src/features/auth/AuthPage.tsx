import { observer } from "mobx-react-lite";
import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useStores } from "../../hooks/useStores";
import { COMMON_TIMEZONES, getBrowserTimezone } from "../../utils/datetime";

export const AuthPage = observer(function AuthPage() {
  const { authStore } = useStores();
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath =
    (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || "/";

  const browserTz = getBrowserTimezone();
  const timezoneOptions = COMMON_TIMEZONES.includes(
    browserTz as (typeof COMMON_TIMEZONES)[number],
  )
    ? [...COMMON_TIMEZONES]
    : [browserTz, ...COMMON_TIMEZONES];

  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [timezone, setTimezone] = useState(browserTz);

  if (authStore.isAuthenticated) {
    return <Navigate to={fromPath} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    let ok = false;
    if (mode === "login") {
      ok = await authStore.login(email.trim(), password);
    } else {
      ok = await authStore.register({
        email: email.trim(),
        password,
        display_name: displayName.trim(),
        timezone,
      });
    }
    if (ok) {
      navigate(fromPath, { replace: true });
    }
  };

  return (
    <div className="mx-auto max-w-md pt-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-semibold text-slate-900">
            {mode === "login" ? "Sign in" : "Create account"}
          </h2>
          <button
            type="button"
            onClick={() => {
              authStore.clearError();
              setMode(mode === "login" ? "register" : "login");
            }}
            className="text-sm font-medium text-slate-600 underline hover:text-slate-900"
          >
            {mode === "login" ? "Need an account?" : "Already have an account?"}
          </button>
        </div>

        <p className="mt-1 text-sm text-slate-600">
          {mode === "login"
            ? "Sign in to manage tasks, reminders, and your AI assistant."
            : "Create a personal account with isolated storage and timezone preferences."}
        </p>

        {authStore.errorMessage ? (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
          >
            {authStore.errorMessage}
          </div>
        ) : null}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="auth-email"
              className="block text-sm font-medium text-slate-700"
            >
              Email
            </label>
            <input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="auth-password"
              className="block text-sm font-medium text-slate-700"
            >
              Password
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>

          {mode === "register" ? (
            <>
              <div>
                <label
                  htmlFor="auth-display-name"
                  className="block text-sm font-medium text-slate-700"
                >
                  Display name
                </label>
                <input
                  id="auth-display-name"
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Alex"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="auth-timezone"
                  className="block text-sm font-medium text-slate-700"
                >
                  Timezone
                </label>
                <select
                  id="auth-timezone"
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
                >
                  {timezoneOptions.map((tz) => (
                    <option key={tz} value={tz}>
                      {tz}
                    </option>
                  ))}
                </select>
              </div>
            </>
          ) : null}

          <button
            type="submit"
            disabled={authStore.isSubmitting}
            className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {authStore.isSubmitting
              ? "Please wait..."
              : mode === "login"
                ? "Sign in"
                : "Create account"}
          </button>
        </form>
      </section>
    </div>
  );
});
