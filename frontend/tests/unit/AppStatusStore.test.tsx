import { describe, expect, it, vi } from "vitest";
import type { HealthService } from "../../src/services/healthService";
import { AppStatusStore } from "../../src/stores/AppStatusStore";
import type { LivenessStatus, ReadinessStatus } from "../../src/types/health";

describe("AppStatusStore", () => {
  it("loads liveness and readiness states and computes healthy status", async () => {
    const liveness: LivenessStatus = {
      status: "ok",
      service: "personal-ai-assistant",
      environment: "test",
    };
    const readiness: ReadinessStatus = {
      status: "ready",
      checks: { database: "ok" },
    };

    const mockHealthApi = {
      getLiveness: vi.fn().mockResolvedValue(liveness),
      getReadiness: vi.fn().mockResolvedValue(readiness),
    } as unknown as HealthService;

    const store = new AppStatusStore(mockHealthApi);
    expect(store.isBackendHealthy).toBe(false);

    await store.refreshStatus();

    expect(store.isLoading).toBe(false);
    expect(store.errorMessage).toBeNull();
    expect(store.liveness).toEqual(liveness);
    expect(store.readiness).toEqual(readiness);
    expect(store.isBackendHealthy).toBe(true);
  });

  it("captures error state when health check fails", async () => {
    const mockHealthApi = {
      getLiveness: vi.fn().mockRejectedValue(new Error("Backend unreachable")),
      getReadiness: vi.fn().mockRejectedValue(new Error("Backend unreachable")),
    } as unknown as HealthService;

    const store = new AppStatusStore(mockHealthApi);
    await store.refreshStatus();

    expect(store.isLoading).toBe(false);
    expect(store.errorMessage).toBe("Backend unreachable");
    expect(store.isBackendHealthy).toBe(false);
  });

  it("prevents stale responses from overwriting newer status", async () => {
    let resolveFirst!: (value: LivenessStatus) => void;
    const firstPromise = new Promise<LivenessStatus>((resolve) => {
      resolveFirst = resolve;
    });

    const getLiveness = vi.fn().mockReturnValueOnce(firstPromise).mockResolvedValueOnce({
      status: "ok",
      service: "new-service",
      environment: "production",
    });

    const getReadiness = vi.fn().mockResolvedValue({
      status: "ready",
      checks: { database: "ok" },
    });

    const store = new AppStatusStore({
      getLiveness,
      getReadiness,
    } as unknown as HealthService);

    const req1 = store.refreshStatus();
    const req2 = store.refreshStatus();
    await req2;

    resolveFirst({
      status: "ok",
      service: "stale-service",
      environment: "development",
    });
    await req1;

    expect(store.liveness?.service).toBe("new-service");
  });
});
