import { observer } from "mobx-react-lite";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { StatusBadge } from "../../components/StatusBadge";
import { useStores } from "../../hooks/useStores";
import { formatDateTimeInTimezone } from "../../utils/datetime";

const QUICK_PROMPTS = [
  "List my tasks",
  "Show my reminders",
  "Remind me in 5 minutes to stretch",
];

export const AssistantPage = observer(function AssistantPage() {
  const { chatStore, authStore } = useStores();
  const [draft, setDraft] = useState("");
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    void chatStore.loadConversations();
  }, [chatStore]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [chatStore.activeConversationId, chatStore.messages.length, chatStore.isSending]);

  const handleSend = async (event: FormEvent) => {
    event.preventDefault();
    if (chatStore.isSending) return;
    const text = draft.trim();
    if (!text) return;
    const sentFromConvId = chatStore.activeConversationId;
    setDraft("");
    const ok = await chatStore.sendMessage(text);
    if (!ok && chatStore.activeConversationId === sentFromConvId) {
      setDraft((current) => (current.trim() ? current : text));
    }
  };

  return (
    <section aria-labelledby="assistant-heading" className="grid gap-6 lg:grid-cols-4">
      <aside className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs lg:col-span-1">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Conversations</h2>
          <button
            type="button"
            disabled={chatStore.isSending}
            onClick={() => chatStore.startNewConversation()}
            className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            New chat
          </button>
        </div>

        <ul className="mt-4 max-h-52 space-y-1.5 overflow-y-auto lg:max-h-[28rem]">
          {chatStore.conversations.length === 0 ? (
            <li className="text-xs text-slate-500">No conversations yet.</li>
          ) : (
            chatStore.conversations.map((conv) => (
              <li key={conv.id}>
                <button
                  type="button"
                  disabled={chatStore.isSending}
                  onClick={() => void chatStore.selectConversation(conv.id)}
                  className={`w-full rounded-lg px-3 py-2 text-left text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
                    chatStore.activeConversationId === conv.id
                      ? "bg-slate-900 text-white"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <div className="font-medium">
                    {conv.title || `${conv.channel} conversation`}
                  </div>
                  <div className="mt-0.5 opacity-75">
                    {formatDateTimeInTimezone(conv.created_at, authStore.userTimezone)}
                  </div>
                </button>
              </li>
            ))
          )}
        </ul>
      </aside>

      <div className="flex min-h-[32rem] flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-3">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
          <div>
            <h2 id="assistant-heading" className="text-lg font-semibold text-slate-900">
              AI Assistant Chat
            </h2>
            <p className="text-xs text-slate-500">
              Controlled LangGraph workflow with tool validation and confirmation gates.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {chatStore.lastTokenUsage ? (
              <span
                data-testid="chat-token-budget"
                className="inline-flex items-center rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700"
              >
                Tokens: {chatStore.lastTokenUsage.totalTokens.toLocaleString()} /{" "}
                {chatStore.lastTokenUsage.tokenBudget.toLocaleString()}
              </span>
            ) : null}
            {chatStore.lastToolExecutions.length > 0 ? (
              <div className="flex flex-wrap gap-1.5" data-testid="tool-activity-badges">
                {chatStore.lastToolExecutions.map((tool, idx) => (
                  <StatusBadge
                    key={`${tool.tool_name}-${idx}`}
                    label={`${tool.tool_name}: ${tool.status} (${tool.duration_ms}ms)`}
                    variant={tool.status === "succeeded" ? "success" : "error"}
                  />
                ))}
              </div>
            ) : null}
          </div>
        </div>

        {chatStore.errorMessage ? (
          <div
            role="alert"
            className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
          >
            {chatStore.errorMessage}
          </div>
        ) : null}

        <div className="my-4 flex-1 space-y-3 overflow-y-auto">
          {chatStore.isLoadingHistory && chatStore.messages.length === 0 ? (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-500">
              Loading conversation...
            </div>
          ) : chatStore.messages.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">
              <p>
                Ask the assistant to list tasks, create reminders, or manage your
                schedule.
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {QUICK_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={chatStore.isSending}
                    onClick={() => void chatStore.sendMessage(prompt)}
                    className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            chatStore.messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${
                  msg.role === "user"
                    ? "justify-end"
                    : msg.role === "system" || msg.role === "tool"
                      ? "justify-center"
                      : "justify-start"
                }`}
              >
                <div
                  className={`max-w-[85%] rounded-xl px-4 py-2.5 text-sm ${
                    msg.role === "user"
                      ? "bg-slate-900 text-white"
                      : msg.role === "system" || msg.role === "tool"
                        ? "border border-slate-200 bg-white font-mono text-xs text-slate-600"
                        : "border border-slate-200 bg-slate-50 text-slate-900"
                  }`}
                >
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                </div>
              </div>
            ))
          )}
          {chatStore.isSending ? (
            <div className="flex justify-start" aria-live="polite">
              <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-500">
                Assistant is thinking...
              </div>
            </div>
          ) : null}
          <div ref={messagesEndRef} />
        </div>

        {chatStore.awaitingConfirmation ? (
          <div
            role="region"
            aria-label="Action confirmation"
            className="mb-3 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
          >
            <p className="font-medium">
              {chatStore.confirmationPrompt ?? "Please confirm this sensitive action."}
            </p>
            <div className="mt-2 flex gap-2">
              <button
                type="button"
                disabled={chatStore.isSending}
                onClick={() => void chatStore.confirmPendingAction(true)}
                className="rounded-md bg-slate-900 px-3 py-1 text-xs font-medium text-white"
              >
                Approve action
              </button>
              <button
                type="button"
                disabled={chatStore.isSending}
                onClick={() => void chatStore.confirmPendingAction(false)}
                className="rounded-md border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700"
              >
                Decline
              </button>
            </div>
          </div>
        ) : null}

        <form onSubmit={(e) => void handleSend(e)} className="flex gap-2">
          <input
            aria-label="Message assistant"
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Ask me to list tasks or create a reminder..."
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
          />
          <button
            type="submit"
            disabled={chatStore.isSending || !draft.trim()}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {chatStore.isSending ? "Sending..." : "Send"}
          </button>
        </form>
      </div>
    </section>
  );
});
