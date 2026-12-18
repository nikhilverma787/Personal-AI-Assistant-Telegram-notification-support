import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { StoreProvider } from "../../src/app/StoreContext";
import { DashboardPage } from "../../src/features/dashboard/DashboardPage";
import type { DashboardService } from "../../src/services/dashboardService";
import type { HealthService } from "../../src/services/healthService";
import { AppStatusStore } from "../../src/stores/AppStatusStore";
import { DashboardStore } from "../../src/stores/DashboardStore";
import { RootStore } from "../../src/stores/RootStore";

describe("DashboardPage", () => {
  it("renders dashboard metrics and backend health status", async () => {
    const mockHealthApi = {
      getLiveness: vi.fn().mockResolvedValue({
        status: "ok",
        service: "personal-ai-assistant",
        environment: "test",
      }),
      getReadiness: vi.fn().mockResolvedValue({
        status: "ready",
        checks: { database: "ok" },
      }),
    } as unknown as HealthService;

    const mockDashboardApi = {
      getSummary: vi.fn().mockResolvedValue({
        tasks_total: 3,
        tasks_pending: 2,
        tasks_in_progress: 0,
        tasks_completed: 1,
        reminders_scheduled: 1,
        reminders_delivered: 0,
        reminders_failed: 0,
      }),
    } as unknown as DashboardService;

    const rootStore = new RootStore({
      appStatusStore: new AppStatusStore(mockHealthApi),
      dashboardStore: new DashboardStore(mockDashboardApi),
    });

    render(
      <StoreProvider store={rootStore}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </StoreProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("metric-tasks-pending")).toHaveTextContent("2");
      expect(screen.getByTestId("metric-tasks-completed")).toHaveTextContent("1");
      expect(screen.getByTestId("metric-reminders-scheduled")).toHaveTextContent("1");
      expect(screen.getByText("Healthy")).toBeInTheDocument();
    });
  });

  it("displays an alert when dashboard API fails", async () => {
    const mockHealthApi = {
      getLiveness: vi.fn().mockRejectedValue(new Error("Connection refused")),
      getReadiness: vi.fn().mockRejectedValue(new Error("Connection refused")),
    } as unknown as HealthService;

    const mockDashboardApi = {
      getSummary: vi.fn().mockRejectedValue(new Error("Dashboard unavailable")),
    } as unknown as DashboardService;

    const rootStore = new RootStore({
      appStatusStore: new AppStatusStore(mockHealthApi),
      dashboardStore: new DashboardStore(mockDashboardApi),
    });

    render(
      <StoreProvider store={rootStore}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </StoreProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Dashboard unavailable/i)).toBeInTheDocument();
      expect(screen.getByText(/Connection refused/i)).toBeInTheDocument();
    });
  });
});
