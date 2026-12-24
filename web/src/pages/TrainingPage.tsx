import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import ItemsPanel from "@/components/training/ItemsPanel";
import ModelsPanel from "@/components/training/ModelsPanel";
import { MergeSetsDialog } from "@/components/training/SetDialogs";
import TokenizerCard from "@/components/training/TokenizerCard";
import TrainingSetList from "@/components/training/TrainingSetList";
import { useTaskDone } from "@/hooks/useTaskDone";
import { useModelsStore } from "@/stores/models";
import { useTrainingStore } from "@/stores/training";
import { Copy, FolderPlus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

export default function TrainingPage() {
  const {
    sets,
    detail,
    loadSets,
    reloadDetail,
    reloadItems,
    copy,
    removeSet,
    merge,
  } = useTrainingStore();
  const [mergeOpen, setMergeOpen] = useState(false);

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
      <div className="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto pr-1">
        {detail ? (
          <>
            <div className="flex h-9 shrink-0 items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2">
                <h2 className="truncate text-lg font-semibold">{detail.name}</h2>
                <span className="shrink-0 text-sm text-muted-foreground">
                  {detail.count} 张
                </span>
                {detail.locked && <Badge variant="secondary">已锁定</Badge>}
                {detail.tokenizer && <Badge variant="outline">分词器 #{detail.tokenizer.id}</Badge>}
              </div>
              <div className="flex shrink-0 gap-2">
                {!detail.locked && (
                  <Button variant="outline" size="sm" onClick={() => setMergeOpen(true)}>
                    <FolderPlus className="size-4" />
                    追加图片集
                  </Button>
                )}
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    const name = prompt("副本名称:", `${detail.name} 副本`);
                    if (name?.trim()) copy(name.trim());
                  }}
                >
                  <Copy className="size-4" />
                  复制
                </Button>
                {!detail.locked && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      if (confirm(`删除训练集「${detail.name}」?仅删索引,图片保留。`)) removeSet();
                    }}
                  >
                    <Trash2 className="size-4" />
                    删除
                  </Button>
                )}
              </div>
            </div>
            <TokenizerCard />
            <ModelsPanel />
            <div className="h-96 shrink-0">
              <ItemsPanel />
            </div>
          </>
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
            {sets.length === 0 ? "左侧新建训练集开始" : "选择训练集"}
          </div>
        )}
      </div>
      {mergeOpen && <MergeSetsDialog onSubmit={merge} onClose={() => setMergeOpen(false)} />}
    </div>
  );
}
