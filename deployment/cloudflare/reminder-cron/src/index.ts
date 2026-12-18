export interface Env {
  BACKEND_URL: string;
  REMINDER_WORKER_SECRET: string;
}

export default {
  async scheduled(
    _controller: ScheduledController,
    env: Env,
    _ctx: ExecutionContext,
  ): Promise<void> {
    const endpoint = `${env.BACKEND_URL.replace(/\/+$/, "")}/internal/reminders/dispatch`;
    const response = await fetch(endpoint, {
      method: "POST",
      headers: {
        "X-Reminder-Worker-Secret": env.REMINDER_WORKER_SECRET,
        "Content-Type": "application/json",
      },
      signal: AbortSignal.timeout(25_000),
    });

    if (!response.ok) {
      const body = await response.text();
      throw new Error(
        `Reminder dispatch failed with status ${response.status}: ${body.slice(0, 300)}`,
      );
    }
  },
};
