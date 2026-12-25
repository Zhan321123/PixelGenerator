import * as api from "@/api/models";
import type { CheckpointInfo, MetricPoint, ModelDetail, ModelInfo, ModelStatus } from "@/api/models";
import { ConfirmDialog } from "@/components/common/Dialog";
import LossChart from "@/components/training/LossChart";
import { CreateModelDialog, DeriveModelDialog, TrainModelDialog } from "@/components/training/ModelDialogs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { bgFillStyle } from "@/lib/bg-fill";
import { useModelsStore } from "@/stores/models";
import { useSettingsStore } from "@/stores/settings";
import { useTasksStore } from "@/stores/tasks";
import { useTrainingStore } from "@/stores/training";
import { GitBranch, Play, Plus, Square, Star, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

const STATUS_LABEL: Record<ModelStatus, { text: string; variant: "default" | "secondary" | "outline" }> = {
  configuring: { text: "待训练", variant: "outline" },
  training: { text: "训练中", variant: "default" },
  idle: { text: "已完成", variant: "secondary" },
};

function fmtBytes(n: number): string {
  if (n >= 1 << 30) return `${(n / (1 << 30)).toFixed(2)} GB`;
  if (n >= 1 << 20) return `${(n / (1 << 20)).toFixed(1)} MB`;
  if (n >= 1 << 10) return `${(n / (1 << 10)).toFixed(1)} KB`;
  return `${n} B`;
}

/** 断点卡片:探针测试图 + 详细信息(loss/批次) + 删除/加星(占位) */
function CheckpointCard({
  modelId,
  ckpt,
  onChanged,
}: {
  modelId: number;
  ckpt: CheckpointInfo;
  onChanged: () => void;
}) {
  const [starred, setStarred] = useState(false); // 加星占位:仅本地态,不持久化
  const [delOpen, setDelOpen] = useState(false);
  const bgFill = useSettingsStore((s) => s.bgFill);
  return (
    <>
      <figure className="w-36 shrink-0 overflow-hidden rounded-lg border bg-card text-card-foreground shadow-sm">
        <div
          className="relative flex aspect-square items-center justify-center border-b"
          style={bgFillStyle(bgFill)}
        >
          {ckpt.has_sample ? (
            <img
              src={api.sampleUrl(modelId, ckpt.id)}
              alt={`step ${ckpt.step}`}
              className="max-h-full max-w-full [image-rendering:pixelated]"
            />
          ) : (
            <span className="text-xs text-muted-foreground">无样图</span>
          )}
          <Button
            variant="secondary"
            size="icon"
            className="absolute right-1 top-1 size-6 bg-background/80"
            title={starred ? "取消加星(占位,暂不持久化)" : "加星(占位,暂不持久化)"}
            onClick={() => setStarred((v) => !v)}
          >
            <Star className={`size-3.5 ${starred ? "fill-yellow-400 text-yellow-400" : ""}`} />
          </Button>
        </div>
        <figcaption className="flex flex-col gap-0.5 p-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium">step {ckpt.step}</span>
            <Button
              variant="ghost"
              size="icon"
              className="size-6 text-muted-foreground hover:text-destructive"
              title="删除断点"
              onClick={() => setDelOpen(true)}
            >
              <Trash2 className="size-3.5" />
            </Button>
          </div>
          <div className="text-[11px] text-muted-foreground">
            loss {ckpt.metrics.loss != null ? ckpt.metrics.loss.toFixed(4) : "—"} · 批次 {ckpt.step}
          </div>
        </figcaption>
      </figure>
      {delOpen && (
        <ConfirmDialog
          title={`删除断点 step ${ckpt.step}`}
          desc="权重/样图及其生成图记录一并真删除,不可恢复。"
          confirmText="删除"
          onConfirm={async () => {
            await api.deleteCheckpoint(modelId, ckpt.id);
            onChanged();
          }}
          onClose={() => setDelOpen(false)}
        />
      )}
    </>
  );
}

/** 模型详情:信息行 + loss/lr 曲线(log 纵轴) + 断点列表;tick(WS 进度)驱动刷新 */
function ModelView({ model, onChanged }: { model: ModelInfo; onChanged: () => Promise<void> }) {
  const [detail, setDetail] = useState<ModelDetail | null>(null);
  const [metrics, setMetrics] = useState<MetricPoint[]>([]);
  const [ckpts, setCkpts] = useState<CheckpointInfo[]>([]);
  const [trainOpen, setTrainOpen] = useState(false);
  const [deriveOpen, setDeriveOpen] = useState(false);
  const [delOpen, setDelOpen] = useState(false);
  const trainTask = useTasksStore((s) =>
    s.tasks.find((t) => t.kind === "train" && t.meta?.model_id === model.id),
  );
  const running = trainTask?.status === "running";
  const tick = trainTask?.progress ?? 0;

  useEffect(() => {
    let live = true;
    Promise.all([api.getModel(model.id), api.listMetrics(model.id), api.listCheckpoints(model.id)]).then(
      ([d, m, c]) => {
        if (live) {
          setDetail(d);
          setMetrics(m);
          setCkpts(c);
        }
      },
    );
    return () => {
      live = false;
    };
  }, [model.id, tick]);

  const reload = () => {
    void api.getModel(model.id).then(setDetail);
    void api.listCheckpoints(model.id).then(setCkpts);
    void onChanged();
  };
  const f = detail?.fixed;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <span className="min-w-0 truncate text-sm font-medium">{model.name}</span>
        <Badge variant={STATUS_LABEL[running ? "training" : model.status].variant}>
          {STATUS_LABEL[running ? "training" : model.status].text}
        </Badge>
        <div className="ml-auto flex shrink-0 gap-1.5">
          {running ? (
            <Button variant="outline" size="sm" onClick={() => api.stopTrain(model.id)}>
              <Square className="size-3.5" />
              停止
            </Button>
          ) : (
            <Button variant="outline" size="sm" onClick={() => setTrainOpen(true)}>
              <Play className="size-3.5" />
              训练
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            disabled={model.ckpt_count === 0 || running}
            title={model.ckpt_count === 0 ? "先训练出断点" : "从断点分叉微调"}
            onClick={() => setDeriveOpen(true)}
          >
            <GitBranch className="size-3.5" />
            派生
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={running}
            title="删除模型"
            onClick={() => setDelOpen(true)}
          >
            <Trash2 className="size-3.5" />
          </Button>
        </div>
      </div>

      {detail && f && (
        <div className="rounded-md border px-3 py-2 text-xs text-muted-foreground">
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            <span>参数量 {f.params_count != null ? `${(f.params_count / 1e6).toFixed(1)}M` : "—"}</span>
            <span>存储 {fmtBytes(detail.storage_bytes)}</span>
            <span>断点 {model.ckpt_count} 个</span>
            <span>创建于 {new Date(detail.created_at).toLocaleString()}</span>
          </div>
          <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
            <span>输出 {f.output_size}×{f.output_size}</span>
            <span>patch {f.patch_size}</span>
            <span>hidden {f.hidden_size}</span>
            <span>heads {f.num_heads}</span>
            <span>mlp {f.mlp_ratio}</span>
            <span>depth {f.depth}</span>
            <span>文本层 {f.text_depth}</span>
            <span>dropout {f.dropout_prob}</span>
            <span>词表 {f.vocab_size}</span>
          </div>
        </div>
      )}

      <LossChart metrics={metrics} />

      {ckpts.length > 0 && (
        <div className="flex flex-wrap gap-3">
          {ckpts.map((c) => (
            <CheckpointCard key={c.id} modelId={model.id} ckpt={c} onChanged={reload} />
          ))}
        </div>
      )}

      {delOpen && (
        <ConfirmDialog
          title={`删除模型「${model.name}」`}
          desc="断点文件一并删除,不可恢复。"
          confirmText="删除"
          onConfirm={async () => {
            await api.deleteModel(model.id);
            await onChanged();
          }}
          onClose={() => setDelOpen(false)}
        />
      )}
      {trainOpen && (
        <TrainModelDialog
          model={model}
          onClose={() => setTrainOpen(false)}
          onSubmit={async (temp) => {
            await api.startTrain(model.id, temp);
            await onChanged();
          }}
        />
      )}
      {deriveOpen && (
        <DeriveModelDialog
          modelId={model.id}
          onClose={() => setDeriveOpen(false)}
          onSubmit={async (ckptId, targetSetId, name) => {
            await api.deriveModel(model.id, ckptId, targetSetId, name);
            await onChanged();
            await useTrainingStore.getState().loadSets(); // 目标集 model_count 刷新
          }}
        />
      )}
    </div>
  );
}

/** 模型页:二级 tab,一个模型一个 tab,末尾新增模型 */
export default function ModelsTab() {
  const detail = useTrainingStore((s) => s.detail);
  const { models, load, reload, clear } = useModelsStore();
  const [activeId, setActiveId] = useState<number | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const trainTick = useTasksStore(
    (s) => s.tasks.filter((t) => t.kind === "train" && t.status === "running").length,
  );

  useEffect(() => {
    if (detail) void load(detail.id);
    else clear();
  }, [detail?.id, detail?.locked, detail?.tokenizer_id, load, clear]);

  // 训练运行/结束时刷新列表(断点数、状态)
  useEffect(() => {
    void reload();
  }, [trainTick, reload]);

  if (!detail) return null;
  const canCreate = detail.locked && !!detail.tokenizer;
  const active = models.find((m) => m.id === activeId) ?? models[models.length - 1] ?? null;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-1 border-b">
        {models.map((m) => (
          <button
            key={m.id}
            className={`-mb-px flex items-center gap-1.5 border-b-2 px-3 py-1.5 text-sm ${
              active?.id === m.id
                ? "border-primary font-medium text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
            onClick={() => setActiveId(m.id)}
          >
            <span
              className={`size-1.5 rounded-full ${
                m.status === "training" ? "bg-primary" : m.status === "idle" ? "bg-muted-foreground" : "bg-border"
              }`}
            />
            {m.name}
          </button>
        ))}
        <button
          className={`-mb-px flex items-center gap-1 border-b-2 border-transparent px-3 py-1.5 text-sm ${
            canCreate ? "text-muted-foreground hover:text-foreground" : "cursor-not-allowed text-muted-foreground/50"
          }`}
          title={canCreate ? "新增模型" : "先训练或借用分词器"}
          onClick={() => canCreate && setCreateOpen(true)}
        >
          <Plus className="size-4" />
          新增模型
        </button>
      </div>

      {active ? (
        <ModelView key={active.id} model={active} onChanged={reload} />
      ) : (
        <div className="text-sm text-muted-foreground">
          {canCreate ? "还没有模型,点击「新增模型」开始" : "该训练集还没有分词器,不能建模型"}
        </div>
      )}

      {createOpen && (
        <CreateModelDialog
          trainingSetId={detail.id}
          onClose={() => setCreateOpen(false)}
          onSubmit={async (name, fixed) => {
            await api.createModel(detail.id, name, fixed);
            await reload();
          }}
        />
      )}
    </div>
  );
}
