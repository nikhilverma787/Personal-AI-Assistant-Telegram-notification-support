import { Navigate, Route, Routes } from "react-router-dom";
import { PageShell } from "../components/PageShell";
import { ProtectedRoute } from "../components/ProtectedRoute";
import { AgentActivityPage } from "../features/activity/AgentActivityPage";
import { AssistantPage } from "../features/assistant/AssistantPage";
import { AuthPage } from "../features/auth/AuthPage";
import { DashboardPage } from "../features/dashboard/DashboardPage";
import { KnowledgePage } from "../features/knowledge/KnowledgePage";
import { RemindersPage } from "../features/reminders/RemindersPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { TasksPage } from "../features/tasks/TasksPage";

export function AppRoutes() {
  return (
    <PageShell>
      <Routes>
        <Route path="/login" element={<AuthPage />} />
        <Route element={<ProtectedRoute />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/tasks" element={<TasksPage />} />
          <Route path="/reminders" element={<RemindersPage />} />
          <Route path="/assistant" element={<AssistantPage />} />
          <Route path="/knowledge" element={<KnowledgePage />} />
          <Route path="/activity" element={<AgentActivityPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </PageShell>
  );
}
