import { expect, test, type Locator, type Page } from "@playwright/test";

const API_BASE = process.env.PLAYWRIGHT_API_URL ?? "http://127.0.0.1:8000";
const WALKTHROUGH_MODE = process.env.RECORD_WALKTHROUGH === "1";

async function walkthroughPause(page: Page, ms = 1600): Promise<void> {
  if (WALKTHROUGH_MODE) {
    await page.waitForTimeout(ms);
  }
}

async function typeField(locator: Locator, value: string): Promise<void> {
  if (WALKTHROUGH_MODE) {
    await locator.clear();
    await locator.pressSequentially(value, { delay: 35 });
  } else {
    await locator.fill(value);
  }
}

test.describe("Personal AI Assistant E2E", () => {
  test("authentication guards, invalid credentials, and full feature flow", async ({
    page,
    request,
  }) => {
    if (WALKTHROUGH_MODE) {
      test.setTimeout(180_000);
    }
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
    await walkthroughPause(page, 1200);

    // 2. Invalid credentials show safe error without stack traces
    await typeField(page.getByLabel(/email/i), "nobody@example.com");
    await typeField(page.getByLabel(/password/i), "wrongpass");
    await page.getByRole("button", { name: /^sign in$/i }).click();
    await expect(page.getByRole("alert")).toContainText(/invalid email or password/i);
    await walkthroughPause(page, 1200);

    // 3. Register primary E2E user
    await page.getByRole("button", { name: /need an account/i }).click();
    await walkthroughPause(page, 600);
    await typeField(page.getByLabel(/email/i), userEmail);
    await typeField(page.getByLabel(/password/i), userPassword);
    await typeField(page.getByLabel(/display name/i), "Nikhil");
    await page.getByLabel(/timezone/i).selectOption("Asia/Kolkata");
    await walkthroughPause(page, 800);
    await page.getByRole("button", { name: /create account/i }).click();

    // Redirects back to the originally requested protected route (/tasks)
    await expect(page).toHaveURL(/\/tasks$/);
    await walkthroughPause(page, 800);
    await page.getByRole("link", { name: /^dashboard$/i }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(
      page.getByRole("heading", { name: /dashboard overview/i }),
    ).toBeVisible();
    await expect(page.getByText(/healthy/i)).toBeVisible();
    await expect(page.getByText(/your workspace is empty/i)).toBeVisible();
    await walkthroughPause(page, 2000);

    // 4. Task management: create, edit, priority change, search, filter, complete, delete dialog
    await page.getByRole("link", { name: /^tasks$/i }).click();
    await walkthroughPause(page, 900);
    await page.getByRole("button", { name: /create task/i }).click();
    await typeField(page.getByLabel(/^title$/i), "Prepare project documentation");
    await page.getByLabel(/^priority$/i).selectOption("high");
    await walkthroughPause(page, 1000);
    await page.getByRole("button", { name: /save task/i }).click();

    await expect(
      page.getByRole("heading", { name: "Prepare project documentation" }),
    ).toBeVisible();
    await walkthroughPause(page, 1600);

    // Edit task
    await page.getByRole("button", { name: /^edit$/i }).click();
    await typeField(page.getByLabel(/edit title/i), "Prepare final architecture docs");
    await page.getByLabel(/edit priority/i).selectOption("urgent");
    await walkthroughPause(page, 1000);
    await page.getByRole("button", { name: /update task/i }).click();
    await expect(
      page.getByRole("heading", { name: "Prepare final architecture docs" }),
    ).toBeVisible();
    await expect(page.getByText("urgent", { exact: true })).toBeVisible();
    await walkthroughPause(page, 1400);

    // Search & filter
    await typeField(page.getByLabel(/search tasks/i), "architecture");
    await walkthroughPause(page, 1200);
    await expect(
      page.getByRole("heading", { name: "Prepare final architecture docs" }),
    ).toBeVisible();
    await page.getByLabel(/search tasks/i).fill("");
    await walkthroughPause(page, 600);

    // Complete task
    await page.getByRole("button", { name: /complete task/i }).click();
    await expect(page.getByText("completed", { exact: true })).toBeVisible();
    await walkthroughPause(page, 1600);

    // Create second task to test cancel deletion + confirmed deletion
    await page.getByRole("button", { name: /create task/i }).click();
    await typeField(page.getByLabel(/^title$/i), "Temporary scratch task");
    await page.getByRole("button", { name: /save task/i }).click();
    await expect(
      page.getByRole("heading", { name: "Temporary scratch task" }),
    ).toBeVisible();
    await walkthroughPause(page, 1000);

    // Cancel deletion
    const deleteButtons = page.getByRole("button", { name: /^delete$/i });
    await deleteButtons.first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await walkthroughPause(page, 1200);
    await page.getByRole("button", { name: /^cancel$/i }).click();
    await expect(
      page.getByRole("heading", { name: "Temporary scratch task" }),
    ).toBeVisible();

    // Confirm deletion
    await page
      .getByRole("button", { name: /^delete$/i })
      .first()
      .click();
    await walkthroughPause(page, 800);
    await page
      .getByRole("dialog")
      .getByRole("button", { name: /delete task/i })
      .click();
    await expect(
      page.getByRole("heading", { name: "Temporary scratch task" }),
    ).not.toBeVisible();
    await walkthroughPause(page, 1400);

    // 5. Reminders: validation + create + edit time + cancel reminder
    await page.getByRole("link", { name: /^reminders$/i }).click();
    await walkthroughPause(page, 900);
    await typeField(page.getByLabel(/reminder message/i), "Submit weekly update");
    await page.getByRole("button", { name: /schedule reminder/i }).click();
    await expect(page.getByRole("alert")).toContainText(/scheduled date and time/i);
    await walkthroughPause(page, 1000);

    await page.getByLabel(/scheduled time/i).fill("2026-12-28T10:30");
    await walkthroughPause(page, 1000);
    await page.getByRole("button", { name: /schedule reminder/i }).click();
    await expect(
      page.getByRole("heading", { name: "Submit weekly update" }),
    ).toBeVisible();
    await walkthroughPause(page, 1600);

    await page.getByRole("button", { name: /edit time/i }).click();
    await page.getByLabel(/new scheduled time/i).fill("2026-12-28T12:00");
    await walkthroughPause(page, 800);
    await page.getByRole("button", { name: /save schedule/i }).click();
    await expect(
      page.getByRole("heading", { name: "Submit weekly update" }),
    ).toBeVisible();
    await walkthroughPause(page, 1200);

    await page.getByRole("button", { name: /cancel reminder/i }).click();
    await walkthroughPause(page, 1000);
    await page
      .getByRole("dialog")
      .getByRole("button", { name: /confirm cancel/i })
      .click();
    await expect(page.getByText("cancelled", { exact: true })).toBeVisible();
    await walkthroughPause(page, 1500);

    // 6. Assistant chat + tool activity + history after refresh
    await page.getByRole("link", { name: /^assistant$/i }).click();
    await walkthroughPause(page, 1000);
    await typeField(page.getByLabel(/message assistant/i), "list tasks");
    await walkthroughPause(page, 1000);
    await page.getByRole("button", { name: /^send$/i }).click();

    await expect(page.getByTestId("tool-activity-badges")).toContainText("list_tasks");
    await expect(page.getByText(/mock assistant response/i)).toBeVisible();
    await walkthroughPause(page, 2200);

    await page.reload();
    await expect(page.getByText("list tasks")).toBeVisible();
    await walkthroughPause(page, 1400);

    // 7. Agent activity & settings & persistence after refresh
    await page.getByRole("link", { name: /^activity$/i }).click();
    await expect(page.getByText(/mock \/ mock-model/i)).toBeVisible();
    await walkthroughPause(page, 2200);

    await page.getByRole("link", { name: /^settings$/i }).click();
    await walkthroughPause(page, 900);
    await page.getByRole("button", { name: /generate telegram link code/i }).click();
    await expect(page.getByText(/\/link LINK-/i)).toBeVisible();
    await walkthroughPause(page, 2000);

    await typeField(page.getByLabel(/memory content/i), "Prefer morning briefings");
    await walkthroughPause(page, 800);
    await page.getByRole("button", { name: /save memory/i }).click();
    await expect(page.getByText("Prefer morning briefings")).toBeVisible();
    await walkthroughPause(page, 2000);

    // 8. Dashboard reflects persisted task counts
    await page.getByRole("link", { name: /^dashboard$/i }).click();
    await expect(page.getByTestId("metric-tasks-completed")).toHaveText("1");
    await walkthroughPause(page, 2500);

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
