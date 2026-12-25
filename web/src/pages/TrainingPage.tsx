import ModelsTab from "@/components/training/ModelsTab";
import OverviewTab from "@/components/training/OverviewTab";
import TokenizerTab from "@/components/training/TokenizerTab";
import TrainingSetList from "@/components/training/TrainingSetList";
import { Badge } from "@/components/ui/badge";
import { useTaskDone } from "@/hooks/useTaskDone";
import { useModelsStore } from "@/stores/models";
import { useTrainingStore } from "@/stores/training";
import { useEffect, useState } from "react";

const TABS = [
  { key: "overview", label: "概览" },
  { key: "tokenizer", label: "分词器" },
  { key: "models", label: "模型" },
] as const;

type TabKey = (typeof TABS)[number]["key"];

export default function TrainingPage() {
  const { sets, detail, loadSets, reloadDetail } = useTrainingStore();
  const [tab, setTab] = useState<TabKey>("overview");

  useEffect(() => {
    loadSets();
  }, [loadSets]);

  useTaskDone((t) => {
    if (t.kind === "tokenize" && t.status === "done") {
      reloadDetail();
      loadSets();
    }
    if (t.kind === "train") {
      void useModelsStore.getState().reload();
      loadSets();
    }
  });

  return (
    <div className="flex h-full gap-4">
      <TrainingSetList />
      <div className="flex min-w-0 flex-1 flex-col gap-3 overflow-hidden">
        {detail ? (
          <>
            <div className="flex h-9 shrink-0 items-center gap-2">
              <h2 className="truncate text-lg font-semibold">{detail.name}</h2>
              <span className="shrink-0 text-sm text-muted-foreground">{detail.count} 张</span>
              {detail.locked && <Badge variant="secondary">已锁定</Badge>}
              {detail.tokenizer && <Badge variant="outline">分词器 #{detail.tokenizer.id}</Badge>}
            </div>
            <div className="flex shrink-0 gap-1 border-b">
              {TABS.map((t) => (
                <button
                  key={t.key}
                  className={`-mb-px border-b-2 px-3 py-1.5 text-sm ${
                    tab === t.key
                      ? "border-primary font-medium text-foreground"
                      : "border-transparent text-muted-foreground hover:text-foreground"
                  }`}
                  onClick={() => setTab(t.key)}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto pr-1">
              {tab === "overview" && <OverviewTab />}
              {tab === "tokenizer" && <TokenizerTab />}
              {tab === "models" && <ModelsTab />}
            </div>
          </>
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
            {sets.length === 0 ? "左侧新建训练集开始" : "选择训练集"}
          </div>
        )}
      </div>
    </div>
  );
}
