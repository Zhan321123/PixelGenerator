import * as api from "@/api/models";
import type { CheckpointInfo, MetricPoint, ModelInfo, ModelStatus } from "@/api/models";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import LossChart from "@/components/training/LossChart";
import { CreateModelDialog, DeriveModelDialog, TrainModelDialog } from "@/components/training/ModelDialogs";
import { useModelsStore } from "@/stores/models";
import { useTasksStore } from "@/stores/tasks";
import { useTrainingStore } from "@/stores/training";
import { ChevronRight, GitBranch, Play, Plus, Square, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

const STATUS_LABEL: Record<ModelStatus, { text: string; variant: "default" | "secondary" | "outline" }> = {
  configuring: { text: "待训练", variant: "outline" },
  training: { text: "训练中", variant: "default" },
  idle: { text: "已完成", variant: "secondary" },
};

/** 展开的模型详情:loss/lr 曲线 + 断点样图;liveTick(WS 进度)驱动刷新 */
function ModelDetailPanel({ modelId, tick }: { modelId: number; tick: number }) {
  const [metrics, setMetrics] = useState<MetricPoint[]>([]);
  const [ckpts, setCkpts] = useState<CheckpointInfo[]>([]);

  useEffect(() => {
    let live = true;
    Promise.all([api.listMetrics(modelId), api.listCheckpoints(modelId)]).then(([m, c]) => {
      if (live) {
        setMetrics(m);
        setCkpts(c);
      }
    });
    return () => {
      live = false;
    };
  }, [modelId, tick]);

  return (
    <div className="mt-2 flex flex-col gap-2 border-t pt-2">
      <LossChart metrics={metrics} />
      {ckpts.length > 0 && (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {ckpts.map((c) => (
            <figure key={c.id} className="shrink-0">
              {c.has_sample ? (
                <img
                  src={api.sampleUrl(modelId, c.id)}
                  alt={`step ${c.step}`}
                  className="h-24 rounded-md border"
                  style={{ imageRendering: "pixelated" }}
                />
              ) : (
                <div className="flex h-24 w-24 items-center justify-center rounded-md border text-xs text-muted-foreground">
                  无样图
                </div>
              )}
              <figcaption className="mt-0.5 text-center text-xs text-muted-foreground">
                step {c.step}
                {c.metrics.loss != null ? ` · ${c.metrics.loss.toFixed(4)}` : ""}
              </figcaption>
            </figure>
          ))}
        </div>
      )}
    </div>
  );
}

function ModelCard({ model, onChanged }: { model: ModelInfo; onChanged: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [trainOpen, setTrainOpen] = useState(false);
  const [deriveOpen, setDeriveOpen] = useState(false);
  const trainTask = useTasksStore((s) =>
    s.tasks.find((t) => t.kind === "train" && t.meta?.model_id === model.id),
  );
  const running = trainTask?.status === "running";
  const status: ModelStatus = running ? "training" : model.status;
  const tick = trainTask?.progress ?? 0;

  return (
    <Card className="gap-2 p-3">
      <div className="flex items-center gap-2">
        <button className="shrink-0 text-muted-foreground" onClick={() => setOpen((o) => !o)}>
          <ChevronRight className={`size-4 transition-transform ${open ? "rotate-90" : ""}`} />
        </button>
        <span className="min-w-0 truncate text-sm font-medium">{model.name}</span>
        <Badge variant={STATUS_LABEL[status].variant}>{STATUS_LABEL[status].text}</Badge>
        <span className="shrink-0 text-xs text-muted-foreground">
          {model.params_count != null ? `${(model.params_count / 1e6).toFixed(1)}M` : ""} · {model.ckpt_count} 断点
        </span>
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
            onClick={async () => {
              if (confirm(`删除模型「${model.name}」?断点文件一并删除,不可恢复。`)) {
                await api.deleteModel(model.id);
                await onChanged();
              }
            }}
          >
            <Trash2 className="size-3.5" />
          </Button>
        </div>
      </div>
      {open && <ModelDetailPanel modelId={model.id} tick={tick} />}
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
    </Card>
  );
}

/** 模型档案列表:新建/训练/停止/派生/删除 + 曲线与断点样图 */
export default function ModelsPanel() {
  const detail = useTrainingStore((s) => s.detail);
  const { models, load, reload, clear } = useModelsStore();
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

  return (
    <section className="flex shrink-0 flex-col gap-2">
      <div className="flex h-8 items-center justify-between">
        <h3 className="text-sm font-medium text-muted-foreground">模型({models.length})</h3>
        <Button
          variant="outline"
          size="sm"
          disabled={!canCreate}
          title={canCreate ? "" : "先训练或借用分词器"}
          onClick={() => setCreateOpen(true)}
        >
          <Plus className="size-4" />
          新建模型
        </Button>
      </div>
      {models.length === 0 ? (
        <div className="text-sm text-muted-foreground">
          {canCreate ? "还没有模型,新建一个开始训练" : "该训练集还没有分词器,不能建模型"}
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          {models.map((m) => (
            <ModelCard key={m.id} model={m} onChanged={reload} />
          ))}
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
    </section>
  );
}
