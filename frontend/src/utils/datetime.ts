export const COMMON_TIMEZONES = [
  "UTC",
  "Asia/Kolkata",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Tokyo",
  "Australia/Sydney",
] as const;

export function getBrowserTimezone(): string {
  try {
    const resolved = Intl.DateTimeFormat().resolvedOptions().timeZone;
    return resolved || "UTC";
  } catch {
    return "UTC";
  }
}

export function formatDateTimeInTimezone(
  isoString: string | null | undefined,
  timezone: string,
): string {
  if (!isoString) {
    return "—";
  }
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return "Invalid date";
  }

  try {
    return new Intl.DateTimeFormat(undefined, {
      timeZone: timezone || "UTC",
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(date);
  } catch {
    return new Intl.DateTimeFormat(undefined, {
      timeZone: "UTC",
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(date);
  }
}

function getTimezoneParts(
  date: Date,
  timezone: string,
): {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
  second: number;
} {
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone || "UTC",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });
  const map: Record<string, string> = {};
  for (const part of formatter.formatToParts(date)) {
    if (part.type !== "literal") {
      map[part.type] = part.value;
    }
  }
  return {
    year: Number(map.year),
    month: Number(map.month),
    day: Number(map.day),
    hour: Number(map.hour) % 24,
    minute: Number(map.minute),
    second: Number(map.second),
  };
}

function isValidWallCalendarDate(
  year: number,
  month: number,
  day: number,
  hour: number,
  minute: number,
  second: number,
): boolean {
  if (month < 1 || month > 12 || day < 1 || day > 31) return false;
  if (hour < 0 || hour > 23 || minute < 0 || minute > 59 || second < 0 || second > 59) {
    return false;
  }
  const probe = new Date(Date.UTC(year, month - 1, day, hour, minute, second));
  return (
    probe.getUTCFullYear() === year &&
    probe.getUTCMonth() === month - 1 &&
    probe.getUTCDate() === day &&
    probe.getUTCHours() === hour &&
    probe.getUTCMinutes() === minute &&
    probe.getUTCSeconds() === second
  );
}

export function toUtcIsoFromLocalInput(
  localDateTimeValue: string,
  timezone?: string,
): string {
  const trimmed = localDateTimeValue.trim();
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(trimmed);
  if (!match) {
    const parsed = new Date(trimmed);
    if (Number.isNaN(parsed.getTime())) {
      throw new Error("Please provide a valid date and time.");
    }
    return parsed.toISOString();
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = Number(match[6] ?? "0");
  if (!isValidWallCalendarDate(year, month, day, hour, minute, second)) {
    throw new Error("Please provide a valid date and time.");
  }

  const targetUtcWallMs = Date.UTC(year, month - 1, day, hour, minute, second);
  const resolvedTz = timezone || "UTC";

  try {
    let candidate = new Date(targetUtcWallMs);
    for (let i = 0; i < 2; i += 1) {
      const zoned = getTimezoneParts(candidate, resolvedTz);
      const zonedWallMs = Date.UTC(
        zoned.year,
        zoned.month - 1,
        zoned.day,
        zoned.hour,
        zoned.minute,
        zoned.second,
      );
      candidate = new Date(candidate.getTime() + (targetUtcWallMs - zonedWallMs));
    }
    // Check whether the resolved wall time matches the requested wall time (catches DST spring-forward gaps)
    const verify = getTimezoneParts(candidate, resolvedTz);
    const verifyWallMs = Date.UTC(
      verify.year,
      verify.month - 1,
      verify.day,
      verify.hour,
      verify.minute,
      verify.second,
    );
    if (verifyWallMs !== targetUtcWallMs) {
      throw new Error(
        `The selected time does not exist in ${resolvedTz} due to daylight saving time.`,
      );
    }
    return candidate.toISOString();
  } catch (error) {
    if (error instanceof Error && error.message.includes("daylight saving time")) {
      throw error;
    }
    // Invalid timezone name: fall back deterministically to UTC instead of browser local
    return new Date(targetUtcWallMs).toISOString();
  }
}

export function toLocalDateTimeInputValue(isoString: string, timezone?: string): string {
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) {
    return "";
  }
  const pad = (n: number) => String(n).padStart(2, "0");
  const resolvedTz = timezone || "UTC";
  try {
    const p = getTimezoneParts(d, resolvedTz);
    return `${p.year}-${pad(p.month)}-${pad(p.day)}T${pad(p.hour)}:${pad(p.minute)}`;
  } catch {
    return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
  }
}
