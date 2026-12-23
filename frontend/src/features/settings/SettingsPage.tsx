import { observer } from "mobx-react-lite";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { useStores } from "../../hooks/useStores";
import type { MemoryItem } from "../../types/domain";
import { COMMON_TIMEZONES, formatDateTimeInTimezone } from "../../utils/datetime";

export const SettingsPage = observer(function SettingsPage() {
  const { authStore, settingsStore } = useStores();

  const [displayName, setDisplayName] = useState(authStore.user?.display_name ?? "");
  const [timezone, setTimezone] = useState(authStore.user?.timezone ?? "UTC");
  const [profileDirty, setProfileDirty] = useState(false);
  const [profileSaved, setProfileSaved] = useState(false);
  const [telegramLinkedMessage, setTelegramLinkedMessage] = useState<string | null>(null);
  const [clipboardError, setClipboardError] = useState<string | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);
  const copyTimerRef = useRef<number | null>(null);

  const [memCategory, setMemCategory] = useState("preference");
  const [memContent, setMemContent] = useState("");
  const [consented, setConsented] = useState(true);
  const [memoryToDelete, setMemoryToDelete] = useState<MemoryItem | null>(null);

  const currentUserTz = authStore.user?.timezone || "UTC";
  const timezoneOptions = COMMON_TIMEZONES.includes(
    currentUserTz as (typeof COMMON_TIMEZONES)[number],
  )
    ? [...COMMON_TIMEZONES]
    : [currentUserTz, ...COMMON_TIMEZONES];

  useEffect(() => {
    settingsStore.clearFeedback();
    authStore.clearError();
    void settingsStore.loadMemories();
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, [settingsStore, authStore]);

  useEffect(() => {
    if (authStore.user && !profileDirty) {
      setDisplayName(authStore.user.display_name);
      setTimezone(authStore.user.timezone);
    }
  }, [authStore.user, profileDirty]);

  const handleSaveProfile = async (event: FormEvent) => {
    event.preventDefault();
    setProfileSaved(false);
    setTelegramLinkedMessage(null);
    setClipboardError(null);
    settingsStore.clearFeedback();
    const ok = await authStore.updateProfile({
      display_name: displayName.trim(),
      timezone,
    });
    if (ok) {
      setProfileDirty(false);
      setProfileSaved(true);
    }
  };

  const handleSaveMemory = async (event: FormEvent) => {
    event.preventDefault();
    setProfileSaved(false);
    setTelegramLinkedMessage(null);
    setClipboardError(null);
    authStore.clearError();
    const ok = await settingsStore.saveMemory({
      category: memCategory.trim(),
      content: memContent.trim(),
      consented,
    });
    if (ok) {
      setMemContent("");
    }
  };

  const handleSyncTelegram = async () => {
    setProfileSaved(false);
    setTelegramLinkedMessage(null);
    setClipboardError(null);
    settingsStore.clearFeedback();
    const ok = await authStore.syncTelegramLink();
    if (ok && authStore.user?.telegram_id) {
      setTelegramLinkedMessage(
        `Telegram account verified and linked (ID ${authStore.user.telegram_id}).`,
      );
    }
  };

  const handleSearchMemories = async (event: FormEvent) => {
    event.preventDefault();
    await settingsStore.loadMemories();
  };

  const handleGenerateTelegramLinkCode = async () => {
    setProfileSaved(false);
    setTelegramLinkedMessage(null);
    setClipboardError(null);
    settingsStore.clearFeedback();
    await authStore.generateTelegramLinkCode();
  };

  const handleConfirmDeleteMemory = async () => {
    if (!memoryToDelete) return;
    setProfileSaved(false);
    setTelegramLinkedMessage(null);
    setClipboardError(null);
    authStore.clearError();
    await settingsStore.deleteMemory(memoryToDelete.id);
    setMemoryToDelete(null);
  };

  const handleCopyCode = async () => {
    const command = `/link ${authStore.telegramLinkCode?.code ?? ""}`;
    setClipboardError(null);
    if (!navigator.clipboard?.writeText) {
      setClipboardError(
        "Clipboard access is unavailable. Please copy the command manually.",
      );
      return;
    }
    try {
      await navigator.clipboard.writeText(command);
      setCopiedCode(true);
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = window.setTimeout(() => setCopiedCode(false), 2000);
    } catch {
      setCopiedCode(false);
      setClipboardError("Could not copy to clipboard. Please copy the command manually.");
    }
  };

  const errorBanner =
    settingsStore.errorMessage || authStore.errorMessage || clipboardError;
  const statusBanner = errorBanner
    ? null
    : settingsStore.successMessage ||
      (profileSaved ? "Profile settings saved." : telegramLinkedMessage);

  return (
    <section aria-labelledby="settings-heading" className="space-y-6">
      <div>
        <h2 id="settings-heading" className="text-2xl font-semibold text-slate-900">
          Settings & Memory
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          Manage timezone preferences, Telegram linking, and authorised assistant
          memories.
        </p>
      </div>

      {errorBanner ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
        >
          {errorBanner}
        </div>
      ) : null}

      {statusBanner ? (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
        >
          {statusBanner}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={(e) => void handleSaveProfile(e)}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
        >
          <h3 className="text-base font-semibold text-slate-900">Profile & Timezone</h3>
          <div>
            <label
              htmlFor="settings-display-name"
              className="block text-sm font-medium text-slate-700"
            >
              Display name
            </label>
            <input
              id="settings-display-name"
              type="text"
              value={displayName}
              onChange={(e) => {
                setDisplayName(e.target.value);
                setProfileDirty(true);
                setProfileSaved(false);
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="settings-timezone"
              className="block text-sm font-medium text-slate-700"
            >
              Timezone
            </label>
            <select
              id="settings-timezone"
              value={timezone}
              onChange={(e) => {
                setTimezone(e.target.value);
                setProfileDirty(true);
                setProfileSaved(false);
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {timezoneOptions.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={authStore.isSubmitting}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {authStore.isSubmitting ? "Saving..." : "Save profile"}
          </button>
        </form>

        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-base font-semibold text-slate-900">Telegram Linking</h3>
          <p className="text-sm text-slate-600">
            Status:{" "}
            {authStore.user?.telegram_id
              ? `Linked (Telegram ID ${authStore.user.telegram_id})`
              : "Not linked"}
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={authStore.isGeneratingLinkCode}
              onClick={() => void handleGenerateTelegramLinkCode()}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              {authStore.isGeneratingLinkCode
                ? "Generating..."
                : "Generate Telegram link code"}
            </button>
            <button
              type="button"
              disabled={authStore.isSyncingTelegram}
              onClick={() => void handleSyncTelegram()}
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {authStore.isSyncingTelegram ? "Checking..." : "Verify & Link Telegram"}
            </button>
          </div>
          {authStore.telegramLinkCode ? (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-800">
              <span>
                Send this command to your Telegram bot:{" "}
                <code className="font-semibold">
                  /link {authStore.telegramLinkCode.code}
                </code>{" "}
                (expires{" "}
                {formatDateTimeInTimezone(
                  authStore.telegramLinkCode.expires_at,
                  authStore.userTimezone,
                )}
                )
              </span>
              <button
                type="button"
                onClick={() => void handleCopyCode()}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
              >
                {copiedCode ? "Copied" : "Copy command"}
              </button>
            </div>
          ) : null}
        </div>
      </div>

      <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-slate-900">Authorised Memories</h3>
          <form onSubmit={(e) => void handleSearchMemories(e)} className="flex gap-2">
            <input
              aria-label="Search memories"
              type="search"
              value={settingsStore.searchQuery}
              onChange={(e) => settingsStore.setSearchQuery(e.target.value)}
              placeholder="Semantic memory search..."
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />
            <button
              type="submit"
              disabled={settingsStore.isLoading}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Search
            </button>
          </form>
        </div>

        <form
          onSubmit={(e) => void handleSaveMemory(e)}
          className="grid gap-3 sm:grid-cols-4"
        >
          <input
            aria-label="Memory category"
            type="text"
            required
            value={memCategory}
            onChange={(e) => setMemCategory(e.target.value)}
            placeholder="preference"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            aria-label="Memory content"
            type="text"
            required
            value={memContent}
            onChange={(e) => setMemContent(e.target.value)}
            placeholder="Prefer concise morning briefings"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm sm:col-span-2"
          />
          <button
            type="submit"
            disabled={settingsStore.isSaving || !consented}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {settingsStore.isSaving ? "Saving..." : "Save memory"}
          </button>
          <label className="flex items-center gap-2 text-xs text-slate-600 sm:col-span-4">
            <input
              type="checkbox"
              checked={consented}
              onChange={(e) => setConsented(e.target.checked)}
            />
            I explicitly consent to storing this preference for assistant context.
          </label>
        </form>

        {settingsStore.isLoading && settingsStore.memories.length === 0 ? (
          <p className="text-sm text-slate-500">Loading memories...</p>
        ) : settingsStore.memories.length === 0 ? (
          <p className="text-sm text-slate-500">No saved memories yet.</p>
        ) : (
          <ul className="space-y-2">
            {settingsStore.memories.map((mem) => (
              <li
                key={mem.id}
                className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <div>
                  <span className="mr-2 rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                    {mem.category}
                  </span>
                  <span>{mem.content}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setMemoryToDelete(mem)}
                  className="text-xs font-medium text-rose-700 hover:underline"
                >
                  Delete
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <ConfirmDialog
        open={memoryToDelete !== null}
        title="Delete memory"
        description={
          memoryToDelete
            ? `Delete saved ${memoryToDelete.category} memory "${memoryToDelete.content}"?`
            : ""
        }
        confirmLabel="Delete memory"
        isBusy={settingsStore.isDeleting}
        onConfirm={() => void handleConfirmDeleteMemory()}
        onCancel={() => setMemoryToDelete(null)}
      />
    </section>
  );
});
