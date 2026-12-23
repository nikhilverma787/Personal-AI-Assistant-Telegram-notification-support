import { expect, test, type Page } from "@playwright/test";

const API_BASE = process.env.PLAYWRIGHT_API_URL ?? "http://127.0.0.1:8000";
const WALKTHROUGH_MODE = process.env.RECORD_WALKTHROUGH === "1";

async function walkthroughPause(page: Page, ms = 1100): Promise<void> {
  if (WALKTHROUGH_MODE) {
    await page.waitForTimeout(ms);
  }
}

test.describe("Personal AI Assistant E2E", () => {
  test("authentication guards, invalid credentials, and full feature flow", async ({
    page,
    request,
  }) => {
    const suffix = Date.now();
    const userEmail = `e2e-${suffix}@example.com`;
    const userPassword = "StrongPassword123!";
    const otherEmail = `other-${suffix}@example.com`;

    // Seed second user for cross-user isolation check
    const otherReg = await request.post(`${API_BASE}/api/v1/auth/register`, {
      data: {
        email: otherEmail,
        password: userPassword,
        display_name: "Other User",
        timezone: "UTC",
      },
    });
    expect(otherReg.status()).toBe(201);
    const otherToken = (await otherReg.json()).access_token as string;
    const otherTaskResp = await request.post(`${API_BASE}/api/v1/tasks`, {
      headers: { Authorization: `Bearer ${otherToken}` },
      data: { title: "Secret Other User Task", priority: "urgent" },
    });
    expect(otherTaskResp.status()).toBe(201);
    const otherTaskId = (await otherTaskResp.json()).id as string;

    // 1. Protected routes redirect unauthenticated users to /login
    await page.goto("/tasks");
    await expect(page).toHaveURL(/\/login$/);

    // 2. Invalid credentials show safe error without stack traces
    await page.getByLabel(/email/i).fill("nobody@example.com");
    await page.getByLabel(/password/i).fill("wrongpass");
    await page.getByRole("button", { name: /^sign in$/i }).click();
    await expect(page.getByRole("alert")).toContainText(/invalid email or password/i);

    // 3. Register primary E2E user
    await page.getByRole("button", { name: /need an account/i }).click();
    await page.getByLabel(/email/i).fill(userEmail);
    await page.getByLabel(/password/i).fill(userPassword);
    await page.getByLabel(/display name/i).fill("Nikhil");
    await page.getByLabel(/timezone/i).selectOption("Asia/Kolkata");
    await page.getByRole("button", { name: /create account/i }).click();

    await expect(page).toHaveURL(/\/$/);
    await expect(
      page.getByRole("heading", { name: /dashboard overview/i }),
    ).toBeVisible();
    await expect(page.getByText(/healthy/i)).toBeVisible();
    await expect(page.getByText(/your workspace is empty/i)).toBeVisible();
    await walkthroughPause(page, 1200);

    // 4. Task management: create, edit, priority change, search, filter, complete, delete dialog
    await page.getByRole("link", { name: /^tasks$/i }).click();
    await page.getByRole("button", { name: /create task/i }).click();
    await page.getByLabel(/^title$/i).fill("Prepare project documentation");
    await page.getByLabel(/^priority$/i).selectOption("high");
    await walkthroughPause(page, 700);
    await page.getByRole("button", { name: /save task/i }).click();

    await expect(
      page.getByRole("heading", { name: "Prepare project documentation" }),
    ).toBeVisible();
    await walkthroughPause(page, 1000);

    // Edit task
    await page.getByRole("button", { name: /^edit$/i }).click();
    await page.getByLabel(/edit title/i).fill("Prepare final architecture docs");
    await page.getByLabel(/edit priority/i).selectOption("urgent");
    await walkthroughPause(page, 700);
    await page.getByRole("button", { name: /update task/i }).click();
    await expect(
      page.getByRole("heading", { name: "Prepare final architecture docs" }),
    ).toBeVisible();
    await expect(page.getByText("urgent", { exact: true })).toBeVisible();

    // Search & filter
    await page.getByLabel(/search tasks/i).fill("architecture");
    await walkthroughPause(page, 700);
    await expect(
      page.getByRole("heading", { name: "Prepare final architecture docs" }),
    ).toBeVisible();
    await page.getByLabel(/search tasks/i).fill("");

    // Complete task
    await page.getByRole("button", { name: /complete task/i }).click();
    await expect(page.getByText("completed", { exact: true })).toBeVisible();
    await walkthroughPause(page, 1000);

    // Create second task to test cancel deletion + confirmed deletion
    await page.getByRole("button", { name: /create task/i }).click();
    await page.getByLabel(/^title$/i).fill("Temporary scratch task");
    await page.getByRole("button", { name: /save task/i }).click();
    await expect(
      page.getByRole("heading", { name: "Temporary scratch task" }),
    ).toBeVisible();

    // Cancel deletion
    const deleteButtons = page.getByRole("button", { name: /^delete$/i });
    await deleteButtons.first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await walkthroughPause(page, 800);
    await page.getByRole("button", { name: /^cancel$/i }).click();
    await expect(
      page.getByRole("heading", { name: "Temporary scratch task" }),
    ).toBeVisible();

    // Confirm deletion
    await page
      .getByRole("button", { name: /^delete$/i })
      .first()
      .click();
    await page
      .getByRole("dialog")
      .getByRole("button", { name: /delete task/i })
      .click();
    await expect(
      page.getByRole("heading", { name: "Temporary scratch task" }),
    ).not.toBeVisible();
    await walkthroughPause(page, 900);

    // 5. Reminders: validation + create + edit time + cancel reminder
    await page.getByRole("link", { name: /^reminders$/i }).click();
    await page.getByLabel(/reminder message/i).fill("Submit weekly update");
    await page.getByRole("button", { name: /schedule reminder/i }).click();
    await expect(page.getByRole("alert")).toContainText(/scheduled date and time/i);

    await page.getByLabel(/scheduled time/i).fill("2026-12-28T10:30");
    await walkthroughPause(page, 700);
    await page.getByRole("button", { name: /schedule reminder/i }).click();
    await expect(
      page.getByRole("heading", { name: "Submit weekly update" }),
    ).toBeVisible();
    await walkthroughPause(page, 1000);

    await page.getByRole("button", { name: /edit time/i }).click();
    await page.getByLabel(/new scheduled time/i).fill("2026-12-28T12:00");
    await page.getByRole("button", { name: /save schedule/i }).click();
    await expect(
      page.getByRole("heading", { name: "Submit weekly update" }),
    ).toBeVisible();

    await page.getByRole("button", { name: /cancel reminder/i }).click();
    await walkthroughPause(page, 700);
    await page
      .getByRole("dialog")
      .getByRole("button", { name: /confirm cancel/i })
      .click();
    await expect(page.getByText("cancelled", { exact: true })).toBeVisible();
    await walkthroughPause(page, 900);

    // 6. Assistant chat + tool activity + history after refresh
    await page.getByRole("link", { name: /^assistant$/i }).click();
    await page.getByLabel(/message assistant/i).fill("list tasks");
    await walkthroughPause(page, 700);
    await page.getByRole("button", { name: /^send$/i }).click();

    await expect(page.getByTestId("tool-activity-badges")).toContainText("list_tasks");
    await expect(page.getByText(/mock assistant response/i)).toBeVisible();
    await walkthroughPause(page, 1400);

    await page.reload();
    await expect(page.getByText("list tasks")).toBeVisible();
    await walkthroughPause(page, 900);

    // 7. Agent activity & settings & persistence after refresh
    await page.getByRole("link", { name: /^activity$/i }).click();
    await expect(page.getByText(/mock \/ mock-model/i)).toBeVisible();
    await walkthroughPause(page, 1300);

    await page.getByRole("link", { name: /^settings$/i }).click();
    await page.getByRole("button", { name: /generate telegram link code/i }).click();
    await expect(page.getByText(/\/link LINK-/i)).toBeVisible();
    await walkthroughPause(page, 1100);

    await page.getByLabel(/memory content/i).fill("Prefer morning briefings");
    await page.getByRole("button", { name: /save memory/i }).click();
    await expect(page.getByText("Prefer morning briefings")).toBeVisible();
    await walkthroughPause(page, 1100);

    // 8. Dashboard reflects persisted task counts
    await page.getByRole("link", { name: /^dashboard$/i }).click();
    await expect(page.getByTestId("metric-tasks-completed")).toHaveText("1");
    await walkthroughPause(page, 1500);

    // 9. Cross-user API isolation check from browser token
    const token = await page.evaluate(() =>
      window.localStorage.getItem("pa_assistant_auth_token"),
    );
    expect(token).toBeTruthy();
    const hijackResp = await request.get(`${API_BASE}/api/v1/tasks/${otherTaskId}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(hijackResp.status()).toBe(404);

    // 10. Expired/invalid token redirects back to /login
    await page.evaluate(() => {
      window.localStorage.setItem("pa_assistant_auth_token", "invalid.jwt.token");
    });
    await page.goto("/tasks");
    await page.reload();
    await expect(page).toHaveURL(/\/login$/);
  });
});
