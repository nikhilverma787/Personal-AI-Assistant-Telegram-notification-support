import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { StoreProvider } from "../../src/app/StoreContext";
import { DashboardPage } from "../../src/features/dashboard/DashboardPage";
import type { HealthService } from "../../src/services/healthService";
import { AppStatusStore } from "../../src/stores/AppStatusStore";
import { RootStore } from "../../src/stores/RootStore";

describe("DashboardPage", () => {
  it("renders backend health statuses from AppStatusStore", async () => {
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

    const rootStore = new RootStore(new AppStatusStore(mockHealthApi));

    render(
      <StoreProvider store={rootStore}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </StoreProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("Online")).toBeInTheDocument();
      expect(screen.getByText("Connected")).toBeInTheDocument();
      expect(screen.getByText("Healthy")).toBeInTheDocument();
    });
  });

  it("displays an alert when backend health check fails", async () => {
    const mockHealthApi = {
      getLiveness: vi.fn().mockRejectedValue(new Error("Connection refused")),
      getReadiness: vi.fn().mockRejectedValue(new Error("Connection refused")),
    } as unknown as HealthService;

    const rootStore = new RootStore(new AppStatusStore(mockHealthApi));

    render(
      <StoreProvider store={rootStore}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </StoreProvider>,
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Connection refused");
    });
  });
});
