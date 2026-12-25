import { type ImageSetInfo } from "@/api/datasets";
import { ConfirmDialog, InputDialog } from "@/components/common/Dialog";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useDatasetsStore } from "@/stores/datasets";
import { FolderOpen, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

/** 图片集侧栏:所有图片集(留存)置顶,普通集可删 */
export default function SetList() {
  const { sets, currentId, select, create, removeSet } = useDatasetsStore();
  const [createOpen, setCreateOpen] = useState(false);
  const [deleting, setDeleting] = useState<ImageSetInfo | null>(null);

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
                  setDeleting(s);
                }}
              >
                <Trash2 className="size-3.5" />
              </button>
            )}
          </div>
        ))}
      </div>
      <div className="border-t pt-2">
        <Button variant="outline" className="w-full" onClick={() => setCreateOpen(true)}>
          <Plus className="size-4" />
          新建图片集
        </Button>
      </div>
      {createOpen && (
        <InputDialog
          title="新建图片集"
          desc="创建空图片集,之后导入 PNG"
          placeholder="图片集名称"
          submitText="创建"
          onSubmit={create}
          onClose={() => setCreateOpen(false)}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title={`删除图片集「${deleting.name}」`}
          desc="仅删除索引,图片本体保留在所有图片集中。"
          confirmText="删除"
          onConfirm={() => removeSet(deleting.id)}
          onClose={() => setDeleting(null)}
        />
      )}
    </div>
  );
}
