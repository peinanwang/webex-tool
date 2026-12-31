// Typed helpers for the Python app's JSON API (listener/api.py).

export type Category = "high" | "regular" | "self";
export type Feedback = "correct" | "should_be_high" | "should_be_regular" | null;

export interface Message {
  id: string; time: string; created: string; sender: string; sender_email: string; space: string;
  is_direct: boolean; text: string; category: Category; reason: string; decided_by: "rule" | "default" | "ai" | "self";
  mentioned_me: boolean; source: "live" | "fetched"; notified: boolean; feedback: Feedback;
}
export interface Rule { id: number; category: "high" | "regular"; match_type: string; value: string; enabled: boolean; label: string; name?: string; source?: string }
export interface AutoReply { id: number; match_type: string; value: string; reply: string; until: string; active: boolean; ended: boolean; enabled: boolean }
export interface ProfileProposal { groups: { label: string; keywords: string[] }[]; people: { name: string; email: string }[]; spaces: { name: string; title: string }[] }
export interface ProfileData { profile: string; ai_triage_on: boolean; pending: ProfileProposal | null; profile_rules: Rule[]; proposed?: boolean }
export interface Card {
  type: "rule" | "message" | "summary"; id: number | string;
  [key: string]: unknown;
}
export interface ChatTurn { id: number; role: "user" | "assistant" | "notice"; text: string; source: "webex" | "ui" | "system"; cards: Card[]; created: string }
export interface Topic { id: number; title: string; started_at: string; turns: number; current: boolean }
export interface Usage { hour: number; day: number; max_hour: number; max_day: number }
export interface Status {
  today: { notified: number; stored: number; rules: number; auto_replies: number; ai_ready: boolean; ai_triage: boolean };
  privacy: { excluded: string[]; redact: boolean; usage: Usage; max_messages: number; ai_triage: boolean };
  user: { name: string | null; email: string | null };
  listener: { mode: string; poll_interval: number; last_ok_at: string | null; last_error: string | null };
  assistant_space: boolean; llm: { configured: boolean; model: string }; ai_triage: boolean; notify_channels: string[];
}
export interface Summary { id: number; kind: string; kind_label: string; scope: string; period: string; filters?: { sender?: string; space?: string }; markdown: string; created: string; delivered_at: string | null; delivered_to: string | null; downloads?: { txt: string; docx: string } }
export interface Contact { email: string; name: string | null; messages: number }
export interface Space { title: string; type: string; messages: number }
export interface Preview { supported: boolean; checked: number; changed: (Message & { new_category: string; new_reason: string })[] }

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not JSON */ }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

const qs = (params: Record<string, string | boolean | number | undefined>) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== "" && v !== false) p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  status: () => request<Status>("GET", "/status"),
  doc: (name: string) => request<{ name: string; markdown: string }>("GET", `/docs/${name}`),

  rules: () => request<Rule[]>("GET", "/rules"),
  addRule: (r: { category: string; match_type: string; value: string }) => request<Rule>("POST", "/rules", r),
  setRuleEnabled: (id: number, enabled: boolean) => request<Rule>("PATCH", `/rules/${id}`, { enabled }),
  deleteRule: (id: number) => request<unknown>("DELETE", `/rules/${id}`),
  testRule: (t: { text: string; sender_email: string; space: string; mentioned: boolean }) =>
    request<{ category: string; reason: string; decided_by: string; ai_would_decide: boolean }>("POST", "/rules/test", t),
  previewRule: (r: { category: string; match_type: string; value: string }) => request<Preview>("POST", "/rules/preview", r),
  contacts: (q: string) => request<Contact[]>("GET", `/contacts${qs({ q })}`),
  spaces: (q: string) => request<Space[]>("GET", `/spaces${qs({ q })}`),
  profile: () => request<ProfileData>("GET", "/focus-profile"),
  setProfile: (text: string) => request<ProfileData>("PUT", "/focus-profile", { text }),
  applyProfile: () => request<Rule[]>("POST", "/focus-profile/apply"),
  autoReplies: () => request<{ auto_replies: AutoReply[]; cooldown_hours: number }>("GET", "/auto-replies"),
  addAutoReply: (a: { reply: string; match_type: string; value: string; until: string }) => request<AutoReply>("POST", "/auto-replies", a),
  setAutoReplyEnabled: (id: number, enabled: boolean) => request<AutoReply>("PATCH", `/auto-replies/${id}`, { enabled }),
  deleteAutoReply: (id: number) => request<AutoReply>("DELETE", `/auto-replies/${id}`),

  chat: (topic?: number) => request<ChatTurn[]>("GET", `/chat${qs({ topic })}`),
  topics: () => request<Topic[]>("GET", "/topics"),
  newTopic: () => request<Topic>("POST", "/topics"),
  send: (text: string) => request<ChatTurn>("POST", "/chat", { text }),

  summaries: (kind = "") => request<Summary[]>("GET", `/summaries${qs({ kind })}`),
  summary: (id: number) => request<Summary>("GET", `/summaries/${id}`),
  createSummary: (s: { hours?: number; start?: string; end?: string; sender?: string; space?: string; scope: string }) => request<Summary>("POST", "/summaries", s),
  regenerate: (id: number) => request<Summary>("POST", `/summaries/${id}/regenerate`),
  email: (id: number) => request<{ outbox_path: string; to: string }>("POST", `/summaries/${id}/email`),

};

// The outbox .eml path ("data/outbox/x.eml") → the browser preview URL of its .html twin.
export const outboxPreviewUrl = (path: string) => `/api/outbox/${path.split("/").pop()!.replace(/\.eml$/, ".html")}`;

// Local date as YYYY-MM-DD (for <input type="date">).
export const localDate = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
