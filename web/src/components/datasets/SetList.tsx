import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useDatasetsStore } from "@/stores/datasets";
import { FolderOpen, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

/** 图片集侧栏:所有图片集(留存)置顶,普通集可删 */
export default function SetList() {
  const { sets, currentId, select, create, removeSet } = useDatasetsStore();
  const [newName, setNewName] = useState("");

  const submit = async () => {
    const name = newName.trim();
    if (!name) return;
    setNewName("");
    await create(name);
  };

  return (
    <div className="flex w-52 shrink-0 flex-col gap-1 border-r pr-3">
      <div className="mb-1 text-xs font-medium text-muted-foreground">图片集</div>
      <div className="min-h-0 flex-1 overflow-auto">
        {sets.map((s) => (
          <div
            key={s.id}
            className={cn(
              "group flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm",
              s.id === currentId
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:bg-accent/50"
            )}
            onClick={() => select(s.id)}
          >
            <FolderOpen className="size-4 shrink-0" />
            <span className="min-w-0 flex-1 truncate" title={s.name}>
              {s.name}
            </span>
            <span className="text-xs tabular-nums">{s.count}</span>
            {s.kind === "normal" && (
              <button
                className="hidden shrink-0 text-muted-foreground hover:text-destructive group-hover:block"
                title="删除图片集(仅删索引)"
                onClick={(e) => {
                  e.stopPropagation();
                  if (confirm(`删除图片集「${s.name}」?图片本体保留在所有图片集中。`))
                    removeSet(s.id);
                }}
              >
                <Trash2 className="size-3.5" />
              </button>
            )}
          </div>
        ))}
      </div>
      <div className="flex gap-1 border-t pt-2">
        <input
          className="h-8 min-w-0 flex-1 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring"
          placeholder="新建图片集"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
        />
        <Button size="icon" variant="outline" className="size-8 shrink-0" onClick={submit}>
          <Plus className="size-4" />
        </Button>
      </div>
    </div>
  );
}
