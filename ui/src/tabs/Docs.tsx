import { useEffect, useState } from "react";
import { api } from "../api";
import { Markdown } from "../components/Markdown";
import { copy } from "../copy";
import { go } from "../router";

// The user guide, the use cases, diagrams, and how rules decide: Markdown files in docs/, rendered here.
const PAGES = ["guide", "use-cases", "diagrams", "rules"] as const;

export function DocsTab({ page }: { page?: string }) {
  const current = (PAGES as readonly string[]).includes(page ?? "") ? page! : "guide";
  const [text, setText] = useState("");
  useEffect(() => { api.doc(current).then((d) => setText(d.markdown)).catch((e) => setText(`⚠️ ${e.message}`)); }, [current]);
  return (
    <div className="flex h-full flex-col">
      <div className="flex gap-1 border-b border-line bg-panel px-6 pt-3">
        {PAGES.map((p) => (
          <button key={p} onClick={() => go("docs", { page: p })}
            className={`rounded-t-lg px-4 py-2 text-sm ${current === p ? "border border-b-0 border-line bg-white font-medium" : "text-muted hover:text-ink"}`}>
            {copy.docs[p]}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-8 py-6">
        <article className="doc mx-auto max-w-3xl text-[15px]"><Markdown text={text || copy.docs.empty} /></article>
      </div>
    </div>
  );
}
