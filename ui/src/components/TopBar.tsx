import { useEffect, useState } from "react";
import { api, type Status } from "../api";
import { copy } from "../copy";
import { useEvents } from "../useEvents";

const secondsAgo = (iso: string | null) => (iso ? Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000)) : null);

// Today at a glance + is everything working (Webex polling, AI, AI usage vs. the limits).
export function TopBar() {
  const [status, setStatus] = useState<Status | null>(null);
  const [, tick] = useState(0);
  const load = () => api.status().then(setStatus).catch(() => setStatus(null));

  useEffect(() => {
    load();
    const refresh = setInterval(load, 10000);
    const clock = setInterval(() => tick((t) => t + 1), 1000);
    return () => { clearInterval(refresh); clearInterval(clock); };
  }, []);
  useEvents({ message_stored: load, reconnected: load });

  const ago = secondsAgo(status?.listener.last_ok_at ?? null);
  const polling = status?.listener.mode === "polling";
  const healthy = status && (!polling || (ago !== null && ago < Math.max(15, status.listener.poll_interval * 5)));
  const today = status?.today;
  const usage = status?.privacy.usage;
  const t = copy.top;

  return (
    <header className="flex h-14 shrink-0 items-center gap-4 border-b border-line bg-panel px-5">
      {today && (
        <div className="flex items-center gap-3 text-sm">
          <span className="font-semibold">{t.today}</span>
          <span className="text-muted"><b className="text-high">{today.notified}</b> {t.notified} · <b className="text-ink">{today.stored}</b> {t.stored}
            {" · "}{today.rules} {t.rules} · {today.auto_replies} {t.autoReplies}</span>
        </div>
      )}
      <div className="flex-1" />
      {status && (
        <div className="flex items-center gap-4 text-xs text-muted">
          <span title={status.listener.last_error ?? ""} className="flex items-center gap-1.5">
            <span className={`h-2 w-2 rounded-full ${healthy ? "bg-ok" : "bg-red-500"}`} />
            {healthy ? copy.health.ok : copy.health.stale}{polling && ago !== null ? ` · ${ago}s ago` : polling ? "" : " · webhook"}
          </span>
          <span className="flex items-center gap-1.5" title={t.usageHint}>
            <span className={`h-2 w-2 rounded-full ${status.llm.configured ? "bg-violet-500" : "bg-gray-300"}`} />
            {status.llm.configured ? `${copy.health.ai} · ${usage?.day ?? 0}${usage?.max_day ? `/${usage.max_day}` : ""} ${t.today_short}` : copy.health.noAi}
          </span>
          {status.ai_triage && <span className="rounded bg-violet-100 px-1.5 py-0.5 text-violet-700">{t.liveTriage}</span>}
          {status.user.name && <span className="hidden lg:inline">{status.user.name}</span>}
        </div>
      )}
      {!status && <span className="text-xs text-red-600">{t.unreachable}</span>}
    </header>
  );
}
