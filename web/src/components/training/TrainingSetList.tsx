import { useTrainingStore } from "@/stores/training";
import { Lock, Plus } from "lucide-react";
import { useState } from "react";
import { CreateSetDialog } from "./SetDialogs";

/** 训练集侧栏 */
export default function TrainingSetList() {
  const { sets, currentId, select, create } = useTrainingStore();
  const [createOpen, setCreateOpen] = useState(false);

  return (
    <div className="flex w-52 shrink-0 flex-col gap-1 border-r pr-3">
      <div className="mb-1 text-xs font-medium text-muted-foreground">训练集</div>
      <div className="min-h-0 flex-1 overflow-auto">
        {sets.map((s) => (
          <div
            key={s.id}
            className={
              s.id === currentId
                ? "flex cursor-pointer items-center gap-2 rounded-md bg-accent px-2 py-1.5 text-sm text-accent-foreground"
                : "flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm text-muted-foreground hover:bg-accent/50"
            }
            onClick={() => select(s.id)}
          >
            {s.locked && <Lock className="size-3.5 shrink-0" />}
            <span className="min-w-0 flex-1 truncate" title={s.name}>
              {s.name}
            </span>
            <span className="text-xs tabular-nums">{s.count}</span>
          </div>
        ))}
        {sets.length === 0 && (
          <div className="px-2 py-1 text-xs text-muted-foreground">暂无训练集</div>
        )}
      </div>
      <div className="border-t pt-2">
        <button
          className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm text-muted-foreground hover:bg-accent/50"
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="size-4" />
          新建训练集
        </button>
      </div>
      {createOpen && (
        <CreateSetDialog onSubmit={create} onClose={() => setCreateOpen(false)} />
      )}
    </div>
  );
}
