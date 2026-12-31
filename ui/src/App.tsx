import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { useRoute } from "./router";
import { ChatTab } from "./tabs/Chat";
import { DocsTab } from "./tabs/Docs";
import { RulesTab } from "./tabs/Rules";
import { SummariesTab } from "./tabs/Summaries";

// The desktop window (D-20): Chat · Summaries · Rules · Docs. Everything runs on this computer.
export default function App() {
  const { page, params } = useRoute();
  return (
    <div className="flex h-full">
      <Sidebar current={page} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="min-h-0 flex-1 overflow-hidden">
          {page === "chat" && <ChatTab />}
          {page === "summaries" && <SummariesTab selectedId={params.id ? Number(params.id) : undefined} />}
          {page === "rules" && <RulesTab />}
          {page === "docs" && <DocsTab page={params.page} />}
        </main>
      </div>
    </div>
  );
}
