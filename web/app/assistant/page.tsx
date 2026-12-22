import { AskPanel, RecommendPanel, SearchPanel } from "@/app/assistant/panels";
import { verifySession } from "@/lib/dal";

export const metadata = { title: "AI-помощник" };

export default async function AssistantPage() {
  await verifySession();
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">AI-помощник</h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <RecommendPanel />
        <div className="space-y-6">
          <SearchPanel />
          <AskPanel />
        </div>
      </div>
    </div>
  );
}
