import { listSetGenerations, type SetGeneration } from "@/api/training";
import { ConfirmDialog, InputDialog } from "@/components/common/Dialog";
import ItemsPanel from "@/components/training/ItemsPanel";
import { MergeSetsDialog } from "@/components/training/SetDialogs";
import { Button } from "@/components/ui/button";
import { useTrainingStore } from "@/stores/training";
import { Copy, FolderPlus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

const CHECKERBOARD =
  "repeating-conic-gradient(var(--color-muted) 0% 25%, transparent 0% 50%) 0 0 / 12px 12px";

function Thumb({ src, alt, title }: { src: string; alt: string; title?: string }) {
  return (
    <div
      className="flex size-20 shrink-0 items-center justify-center rounded-md border"
      style={{ background: CHECKERBOARD }}
      title={title}
    >
      <img src={src} alt={alt} loading="lazy" className="max-h-20 max-w-20 [image-rendering:pixelated]" />
    </div>
  );
}

/** 概览:全部图片(锁定前可编辑) → 信息与操作 → 最近生成图 */
export default function OverviewTab() {
  const { detail, copy, removeSet, merge } = useTrainingStore();
  const [gens, setGens] = useState<SetGeneration[]>([]);
  const [mergeOpen, setMergeOpen] = useState(false);
  const [copyOpen, setCopyOpen] = useState(false);
  const [delOpen, setDelOpen] = useState(false);
  const setId = detail?.id;

  useEffect(() => {
    setGens([]);
    if (setId != null) listSetGenerations(setId, 12).then(setGens);
  }, [setId]);

  if (!detail) return null;

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="min-h-0 flex-1">
        <ItemsPanel />
      </div>

      <div className="flex shrink-0 flex-wrap items-center gap-x-5 gap-y-2 text-sm">
        <span><span className="text-muted-foreground">名称 </span>{detail.name}</span>
        <span><span className="text-muted-foreground">图片 </span>{detail.count} 张</span>
        <span><span className="text-muted-foreground">创建于 </span>{new Date(detail.created_at).toLocaleString()}</span>
        <span>
          <span className="text-muted-foreground">来源 </span>
          {detail.source_sets.length > 0 ? detail.source_sets.join("、") : "—"}
        </span>
        <span><span className="text-muted-foreground">模型 </span>{detail.model_count} 个 · 断点 {detail.ckpt_count} 个</span>
        <span className="ml-auto flex gap-2">
          {!detail.locked && (
            <Button variant="outline" size="sm" onClick={() => setMergeOpen(true)}>
              <FolderPlus className="size-4" />
              追加图片集
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => setCopyOpen(true)}
          >
            <Copy className="size-4" />
            复制训练集
          </Button>
          {!detail.locked && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDelOpen(true)}
            >
              <Trash2 className="size-4" />
              删除
            </Button>
          )}
        </span>
      </div>

      {gens.length > 0 && (
        <section className="flex shrink-0 flex-col gap-2">
          <h3 className="text-sm font-medium text-muted-foreground">最近生成图</h3>
          <div className="flex flex-wrap gap-2">
            {gens.map((g) => (
              <Thumb
                key={g.id}
                src={`/api/generate/${g.id}/image`}
                alt={g.prompt}
                title={`${g.prompt} · ${g.model_name} step ${g.step}`}
              />
            ))}
          </div>
        </section>
      )}

      {mergeOpen && <MergeSetsDialog onSubmit={merge} onClose={() => setMergeOpen(false)} />}
      {copyOpen && (
        <InputDialog
          title="复制训练集"
          desc="复制图片索引快照,副本与原训练集互不影响"
          initial={`${detail.name} 副本`}
          submitText="复制"
          onSubmit={copy}
          onClose={() => setCopyOpen(false)}
        />
      )}
      {delOpen && (
        <ConfirmDialog
          title={`删除训练集「${detail.name}」`}
          desc="仅删索引,图片保留。"
          confirmText="删除"
          onConfirm={removeSet}
          onClose={() => setDelOpen(false)}
        />
      )}
    </div>
  );
}
