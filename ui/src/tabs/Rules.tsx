import { useEffect, useState } from "react";
import { api, type AutoReply, type Contact, type Preview, type ProfileData, type Rule, type Space } from "../api";
import { Button, CategoryChip, ErrorNote, PageHeader, Toggle } from "../components/Chips";
import { copy } from "../copy";
import { useRoute } from "../router";

const MATCH_TYPES = ["sender", "space", "keyword", "mention", "topic"] as const;

function ruleText(r: Pick<Rule, "match_type" | "value" | "name">) {
  if (r.match_type === "keyword" && r.name) return <>Messages about <b>{r.name}</b> <span className="text-xs text-muted">({r.value})</span></>;
  switch (r.match_type) {
    case "sender": return <>Messages from <b>{r.value}</b></>;
    case "space": return <>Anything in <b>{r.value}</b></>;
    case "keyword": return <>Messages containing “<b>{r.value}</b>”</>;
    case "mention": return <>When I'm <b>@mentioned</b></>;
    default: return <>Anything about <b>{r.value}</b> <span className="text-xs text-violet-600">(judged by AI)</span></>;
  }
}

export function RulesTab() {
  const { params } = useRoute();
  const [rules, setRules] = useState<Rule[]>([]);
  const [error, setError] = useState<string | null>(null);
  const load = () => api.rules().then(setRules).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  return (
    <div className="h-full overflow-y-auto">
      <PageHeader title={copy.rules.title} subtitle={copy.rules.subtitle} />
      <div className="mx-auto flex max-w-4xl flex-col gap-6 px-6 py-6">
        <ErrorNote error={error} />
        <section className="overflow-hidden rounded-xl border border-line bg-panel">
          {rules.length === 0 && <p className="px-5 py-6 text-sm text-muted">{copy.rules.empty}</p>}
          {rules.map((r) => (
            <div key={r.id} className={`flex items-center gap-4 border-b border-line px-5 py-3 last:border-b-0 ${r.enabled ? "" : "opacity-55"}`}>
              <span className="w-8 font-mono text-xs text-muted">#{r.id}</span>
              <span className="flex-1 text-sm">{ruleText(r)}</span>
              <span className="text-muted">→</span>
              <CategoryChip category={r.category} rule />
              <Toggle on={r.enabled} label="Rule on/off" onChange={async (v) => { await api.setRuleEnabled(r.id, v); load(); }} />
              <button className="text-sm text-muted hover:text-red-600" title="Delete"
                onClick={async () => { if (confirm(copy.rules.deleteConfirm)) { await api.deleteRule(r.id); load(); } }}>🗑</button>
            </div>
          ))}
        </section>
        <NewRule key={JSON.stringify(params)} initial={params} onSaved={load} />
        <TryIt />
        <Profile onSaved={load} />
        <AutoReplies />
      </div>
    </div>
  );
}

function NewRule({ initial, onSaved }: { initial: Record<string, string>; onSaved: () => void }) {
  const [category, setCategory] = useState(initial.category || "high");
  const [matchType, setMatchType] = useState(initial.match_type || "sender");
  const [value, setValue] = useState(initial.value || "");
  const [suggestions, setSuggestions] = useState<(Contact | Space)[]>([]);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    setPreview(null); setError(null); setSaved(false);
    if (matchType === "sender") api.contacts(value).then(setSuggestions);
    else if (matchType === "space") api.spaces(value).then(setSuggestions);
    else setSuggestions([]);
  }, [matchType, value, category]);

  const rule = { category, match_type: matchType, value: matchType === "mention" ? "" : value };
  const runPreview = async () => {
    try { setPreview(await api.previewRule(rule)); setError(null); } catch (e) { setError((e as Error).message); }
  };
  const save = async () => {
    try { await api.addRule(rule); setValue(""); setSaved(true); onSaved(); } catch (e) { setError((e as Error).message); }
  };

  const input = "rounded-lg border border-line bg-white px-2.5 py-1.5 text-sm";
  return (
    <section className="rounded-xl border border-line bg-panel p-5">
      <h2 className="mb-3 font-semibold">{copy.rules.add}</h2>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <select className={input} value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="high">🔔 Notify me</option><option value="regular">🔕 Mute (store quietly)</option>
        </select>
        <span className="text-muted">{copy.rules.when}</span>
        <select className={input} value={matchType} onChange={(e) => setMatchType(e.target.value)}>
          {MATCH_TYPES.map((t) => <option key={t} value={t}>{copy.matchTypes[t]}</option>)}
        </select>
        {matchType !== "mention" && (
          <>
            {(matchType === "sender" || matchType === "space") && <span className="text-muted">{copy.rules.is}</span>}
            <input className={`${input} min-w-64 flex-1`} value={value} onChange={(e) => setValue(e.target.value)} list="rule-suggestions"
              placeholder={matchType === "sender" ? "bob@example.com" : matchType === "space" ? "Space title" : matchType === "keyword" ? "outage" : "the Q3 launch"} />
            <datalist id="rule-suggestions">
              {suggestions.map((s) => "email" in s
                ? <option key={s.email} value={s.email}>{s.name ?? ""}</option>
                : <option key={s.title} value={s.title}>{s.type === "direct" ? "1:1" : "space"}</option>)}
            </datalist>
          </>
        )}
      </div>
      <div className="mt-3 flex items-center gap-2">
        <Button kind="primary" onClick={save}>{copy.rules.save}</Button>
        <Button onClick={runPreview}>{copy.rules.preview}</Button>
        {saved && <span className="text-sm text-ok">✓ Saved. It applies from the next message.</span>}
      </div>
      <div className="mt-3"><ErrorNote error={error} /></div>
      {preview && (
        <div className="mt-3 rounded-lg bg-canvas p-3 text-sm">
          {!preview.supported ? copy.rules.previewTopic
            : preview.changed.length === 0 ? `${copy.rules.previewNone} (checked ${preview.checked})`
              : (
                <>
                  <div className="mb-2 font-medium">Would change {preview.changed.length} of today's {preview.checked} messages:</div>
                  <ul className="space-y-1">
                    {preview.changed.slice(0, 10).map((m) => (
                      <li key={m.id} className="flex items-center gap-2">
                        <span className="text-xs text-muted">{m.time}</span><b>{m.sender}</b>
                        <span className="min-w-0 flex-1 truncate text-muted">{m.text}</span>
                        <CategoryChip category={m.category} /> → <CategoryChip category={m.new_category} />
                      </li>
                    ))}
                  </ul>
                </>
              )}
        </div>
      )}
    </section>
  );
}

function TryIt() {
  const [t, setT] = useState({ text: "", sender_email: "", space: "", mentioned: false });
  const [res, setRes] = useState<Awaited<ReturnType<typeof api.testRule>> | null>(null);
  const input = "rounded-lg border border-line bg-white px-2.5 py-1.5 text-sm";
  return (
    <section className="rounded-xl border border-line bg-panel p-5">
      <h2 className="mb-3 font-semibold">{copy.rules.testTitle}</h2>
      <div className="flex flex-wrap gap-2">
        <input className={input} placeholder="sender email" value={t.sender_email} onChange={(e) => setT({ ...t, sender_email: e.target.value })} />
        <input className={input} placeholder="space title" value={t.space} onChange={(e) => setT({ ...t, space: e.target.value })} />
        <input className={`${input} min-w-64 flex-1`} placeholder="message text" value={t.text} onChange={(e) => setT({ ...t, text: e.target.value })} />
        <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={t.mentioned} onChange={(e) => setT({ ...t, mentioned: e.target.checked })} /> @me</label>
        <Button onClick={async () => setRes(await api.testRule(t))}>{copy.rules.testButton}</Button>
      </div>
      {res && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <CategoryChip category={res.category} />
          <span>because <b>{res.decided_by === "rule" ? res.reason : res.reason === "default:mention" ? "you're @mentioned" : "no rule matches"}</b></span>
          {res.ai_would_decide && <span className="text-violet-700">· for a real message, the AI would decide</span>}
          <span className="text-muted">· {res.category === "high" ? copy.rules.testWouldNotify : copy.rules.testMuted}</span>
        </div>
      )}
    </section>
  );
}

// The focus profile: the user describes what's urgent; the AI suggests keyword/people/space rules once;
// nothing is saved until "Save these rules". Incoming messages are then matched by keywords, no AI.
function Profile({ onSaved }: { onSaved: () => void }) {
  const [text, setText] = useState("");
  const [data, setData] = useState<ProfileData | null>(null);
  const [state, setState] = useState<{ busy: boolean; applied: boolean; noAi: boolean; error: string | null }>({ busy: false, applied: false, noAi: false, error: null });
  useEffect(() => { api.profile().then((p) => { setText(p.profile); setData(p); }); }, []);
  const run = async (fn: () => Promise<void>) => {
    setState({ busy: true, applied: false, noAi: false, error: null });
    try { await fn(); } catch (e) { setState({ busy: false, applied: false, noAi: false, error: (e as Error).message }); }
  };
  const pending = data?.pending;
  return (
    <section className="rounded-xl border border-line bg-panel p-5">
      <h2 className="font-semibold">{copy.rules.profileTitle}</h2>
      <p className="mb-3 text-sm text-muted">{copy.rules.profileHint}</p>
      <textarea className="h-24 w-full rounded-lg border border-line p-3 text-sm" value={text} onChange={(e) => setText(e.target.value)} />
      <div className="mt-2 flex items-center gap-2">
        <Button kind="primary" disabled={state.busy} onClick={() => run(async () => {
          const p = await api.setProfile(text);
          setData(p);
          setState({ busy: false, applied: false, noAi: !p.proposed, error: null });
        })}>{copy.rules.profileSave}</Button>
        {data && data.profile_rules.length > 0 && <span className="text-xs text-muted">{data.profile_rules.length} {copy.rules.profileCurrent}</span>}
      </div>
      {state.noAi && <p className="mt-2 text-sm text-muted">{copy.rules.profileNoAi}</p>}
      {pending && (
        <div className="mt-3 rounded-lg border border-line p-3 text-sm">
          <p className="mb-2 font-medium">{copy.rules.profileProposal}</p>
          <ul className="list-disc space-y-1 pl-5">
            {pending.groups.map((g) => <li key={g.label}><b>{g.label}</b>: {g.keywords.join(", ")}</li>)}
            {pending.people.map((p) => <li key={p.name}>{copy.rules.profileFrom} <b>{p.name}</b> {p.email ? `(${p.email})` : <i className="text-muted">({copy.rules.profileSkipped})</i>}</li>)}
            {pending.spaces.map((s) => <li key={s.name}>{copy.rules.profileIn} <b>{s.title || s.name}</b> {!s.title && <i className="text-muted">({copy.rules.profileSkipped})</i>}</li>)}
          </ul>
          <div className="mt-3">
            <Button kind="primary" disabled={state.busy} onClick={() => run(async () => {
              await api.applyProfile();
              setData(await api.profile());
              setState({ busy: false, applied: true, noAi: false, error: null });
              onSaved();
            })}>{copy.rules.profileApply}</Button>
          </div>
        </div>
      )}
      {state.applied && <p className="mt-2 text-sm text-ok">{copy.rules.profileApplied}</p>}
      <div className="mt-2"><ErrorNote error={state.error} /></div>
    </section>
  );
}

// Auto-replies: sent as the user (through their integration login) when a message matches. No AI.
const AUTO_TYPES = ["direct_or_mention", "sender", "space", "keyword"] as const;

function AutoReplies() {
  const [items, setItems] = useState<AutoReply[]>([]);
  const [hours, setHours] = useState(4);
  const [form, setForm] = useState({ reply: "", match_type: "direct_or_mention", value: "", until: "" });
  const [error, setError] = useState<string | null>(null);
  const t = copy.autoReplies;
  const load = () => api.autoReplies().then((d) => { setItems(d.auto_replies); setHours(d.cooldown_hours); }).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);
  return (
    <section className="rounded-xl border border-line bg-panel p-5">
      <h2 className="font-semibold">{t.title}</h2>
      <p className="mb-3 text-sm text-muted">{t.hint.replace("{hours}", String(hours))}</p>
      {items.length === 0 && <p className="mb-3 text-sm text-muted">{t.empty}</p>}
      {items.map((a) => (
        <div key={a.id} className={`mb-2 flex items-center gap-3 rounded-lg border border-line px-3 py-2 text-sm ${a.enabled ? "" : "opacity-55"}`}>
          <span className="w-8 font-mono text-xs text-muted">#{a.id}</span>
          <span className="flex-1">
            {t.types[a.match_type as keyof typeof t.types]}{a.value && <> <b>{a.value}</b></>}
            <span className={a.ended ? "text-red-600" : "text-muted"}> · {a.until ? `${t.untilLabel} ${a.until}${a.ended ? ` (${t.ended})` : ""}` : t.noEnd}</span>
            <div className="text-muted">🤖 “{a.reply}”</div>
          </span>
          <Toggle on={a.enabled} label="Auto-reply on/off" onChange={async (v) => { await api.setAutoReplyEnabled(a.id, v); load(); }} />
          <button className="text-muted hover:text-red-600" title="Delete"
            onClick={async () => { if (confirm(t.deleteConfirm)) { await api.deleteAutoReply(a.id); load(); } }}>🗑</button>
        </div>
      ))}
      <div className="mt-3 flex flex-col gap-2 text-sm">
        <label className="flex items-center gap-2">{t.when}
          <select className="rounded border border-line px-2 py-1" value={form.match_type} onChange={(e) => setForm({ ...form, match_type: e.target.value })}>
            {AUTO_TYPES.map((k) => <option key={k} value={k}>{t.types[k]}</option>)}
          </select>
          {form.match_type !== "direct_or_mention" && (
            <input className="flex-1 rounded border border-line px-2 py-1" placeholder={t.value} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
          )}
        </label>
        <label className="flex items-center gap-2">{t.reply}
          <input className="flex-1 rounded border border-line px-2 py-1" placeholder={t.replyPlaceholder} value={form.reply} onChange={(e) => setForm({ ...form, reply: e.target.value })} />
        </label>
        <label className="flex items-center gap-2">{t.until}
          <input className="w-44 rounded border border-line px-2 py-1" placeholder="18:00" value={form.until} onChange={(e) => setForm({ ...form, until: e.target.value })} />
          <span className="text-xs text-muted">{t.untilHint}</span>
        </label>
        <div>
          <Button kind="primary" onClick={async () => {
            try { await api.addAutoReply(form); setForm({ ...form, reply: "", value: "", until: "" }); setError(null); load(); } catch (e) { setError((e as Error).message); }
          }}>{t.add}</Button>
        </div>
        <ErrorNote error={error} />
      </div>
    </section>
  );
}
