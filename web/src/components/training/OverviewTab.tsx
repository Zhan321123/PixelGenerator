import { imageUrl, type ImageItem } from "@/api/datasets";
import {
  listSetGenerations,
  sampleTrainingItems,
  type SetGeneration,
} from "@/api/training";
import ItemsPanel from "@/components/training/ItemsPanel";
import { MergeSetsDialog } from "@/components/training/SetDialogs";
import { Button } from "@/components/ui/button";
import { useTrainingStore } from "@/stores/training";
import { Copy, FolderPlus, RefreshCw, Trash2 } from "lucide-react";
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

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex shrink-0 flex-col gap-2">
      <h3 className="text-sm font-medium text-muted-foreground">{title}</h3>
      {children}
    </section>
  );
}

/** 概览:随机预览 → 描述 → 操作 → 最近生成图 → 全部图片(锁定前可编辑) */
export default function OverviewTab() {
  const { detail, copy, removeSet, merge } = useTrainingStore();
  const [sample, setSample] = useState<ImageItem[]>([]);
  const [gens, setGens] = useState<SetGeneration[]>([]);
  const [mergeOpen, setMergeOpen] = useState(false);
  const setId = detail?.id;

  const refreshSample = () => {
    if (setId != null) sampleTrainingItems(setId, 10).then(setSample);
  };

  useEffect(() => {
    setSample([]);
    setGens([]);
    if (setId == null) return;
    sampleTrainingItems(setId, 10).then(setSample);
    listSetGenerations(setId, 12).then(setGens);
  }, [setId]);

  if (!detail) return null;

  return (
    <div className="flex flex-col gap-5">
      <Section title="随机预览">
        <div className="flex items-start gap-2">
          <div className="flex flex-wrap gap-2">
            {sample.map((i) => (
              <Thumb key={i.ref} src={imageUrl(i.ref)} alt={i.name} title={i.name} />
            ))}
            {sample.length === 0 && (
              <div className="text-sm text-muted-foreground">训练集为空</div>
            )}
          </div>
          <Button variant="ghost" size="icon" className="size-8 shrink-0" title="换一批" onClick={refreshSample}>
            <RefreshCw className="size-4" />
          </Button>
        </div>
      </Section>

      <Section title="信息">
        <div className="grid grid-cols-2 gap-x-8 gap-y-1.5 text-sm sm:grid-cols-3">
          <div className="text-muted-foreground">名称</div>
          <div className="col-span-1 sm:col-span-2">{detail.name}</div>
          <div className="text-muted-foreground">图片数量</div>
          <div className="col-span-1 sm:col-span-2">{detail.count} 张</div>
          <div className="text-muted-foreground">创建日期</div>
          <div className="col-span-1 sm:col-span-2">{new Date(detail.created_at).toLocaleString()}</div>
          <div className="text-muted-foreground">来源图片集</div>
          <div className="col-span-1 sm:col-span-2">
            {detail.source_sets.length > 0 ? detail.source_sets.join("、") : "—"}
          </div>
          <div className="text-muted-foreground">模型</div>
          <div className="col-span-1 sm:col-span-2">
            {detail.model_count} 个模型 · {detail.ckpt_count} 个断点
          </div>
        </div>
      </Section>

      <Section title="操作">
        <div className="flex gap-2">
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
            复制训练集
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
      </Section>

      {gens.length > 0 && (
        <Section title="最近生成图">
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
        </Section>
      )}

      <Section title="全部图片">
        <div className="h-96">
          <ItemsPanel />
        </div>
      </Section>

      {mergeOpen && <MergeSetsDialog onSubmit={merge} onClose={() => setMergeOpen(false)} />}
    </div>
  );
}
