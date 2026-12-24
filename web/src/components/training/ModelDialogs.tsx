import {
  compatibleCheckpoints,
  estimateParams,
  getModel,
  listCheckpoints,
  type CheckpointInfo,
  type CompatCheckpoint,
  type FixedParamsInput,
  type ModelInfo,
  type TempParams,
} from "@/api/models";
import { listTrainingSets, type TrainingSetInfo } from "@/api/training";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useEffect, useState } from "react";

const inputCls =
  "h-7 w-28 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring";

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="flex items-center justify-between gap-3 text-sm" title={hint}>
      <span className="shrink-0 text-muted-foreground">{label}</span>
      {children}
    </label>
  );
}

function Dialog({
  title,
  desc,
  onClose,
  children,
}: {
  title: string;
  desc: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={onClose}>
      <Card className="max-h-[85vh] w-[440px] overflow-auto" onClick={(e) => e.stopPropagation()}>
        <CardHeader>
          <CardTitle className="text-base">{title}</CardTitle>
          <CardDescription>{desc}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-2.5 pb-6">{children}</CardContent>
      </Card>
    </div>
  );
}

/** 新建模型:固定参数 + 实时参数量估算(创建即落地,开训后锁定) */
export function CreateModelDialog({
  trainingSetId,
  onSubmit,
  onClose,
}: {
  trainingSetId: number;
  onSubmit: (name: string, fixed: FixedParamsInput) => Promise<void>;
  onClose: () => void;
}) {
  const [name, setName] = useState("");
  const [fixed, setFixed] = useState<FixedParamsInput>({
    output_size: 16,
    patch_size: 2,
    hidden_size: 384,
    num_heads: 6,
    mlp_ratio: 4.0,
    dropout_prob: 0.1,
    depth: 10,
    text_depth: 2,
  });
  const [estimate, setEstimate] = useState<number | null>(null);
  const [estError, setEstError] = useState("");
  const [busy, setBusy] = useState(false);

  const patchOptions = [1, 2, 4, 8].filter((p) => fixed.output_size % p === 0);
  const patchValid = patchOptions.includes(fixed.patch_size);

  useEffect(() => {
    if (!patchValid) return;
    let live = true;
    const timer = setTimeout(() => {
      estimateParams(trainingSetId, fixed)
        .then((r) => {
          if (live) {
            setEstimate(r.params);
            setEstError("");
          }
        })
        .catch((e) => {
          if (live) {
            setEstimate(null);
            setEstError(e.response?.data?.detail ?? "参数不合法");
          }
        });
    }, 250);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [fixed, trainingSetId, patchValid]);

  const set = (patch: Partial<FixedParamsInput>) => setFixed((f) => ({ ...f, ...patch }));

  return (
    <Dialog
      title="新建模型"
      desc="固定参数创建即落地,开训后不可修改;mean/std 按训练集自动估算"
      onClose={onClose}
    >
      <Field label="名称">
        <input className={inputCls} placeholder="留空自动命名" value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label="输出尺寸 outputSize" hint="训练输入图/生成输出图的分辨率,16 的倍数">
        <select
          className={inputCls}
          value={fixed.output_size}
          onChange={(e) => {
            const output_size = Number(e.target.value);
            setFixed((f) => ({
              ...f,
              output_size,
              patch_size: output_size % f.patch_size === 0 ? f.patch_size : 2,
            }));
          }}
        >
          {[16, 32, 64].map((s) => (
            <option key={s} value={s}>
              {s}×{s}
            </option>
          ))}
        </select>
      </Field>
      <Field label="patchSize">
        <select
          className={inputCls}
          value={patchValid ? fixed.patch_size : ""}
          onChange={(e) => set({ patch_size: Number(e.target.value) })}
        >
          {patchOptions.map((p) => (
            <option key={p} value={p}>
              {p}×{p}
            </option>
          ))}
        </select>
      </Field>
      <Field label="hiddenSize" hint="须被 numHead 整除,且 head_dim 被 4 整除(RoPE)">
        <input type="number" className={inputCls} min={64} step={32} value={fixed.hidden_size}
          onChange={(e) => set({ hidden_size: Number(e.target.value) })} />
      </Field>
      <Field label="numHead">
        <input type="number" className={inputCls} min={1} value={fixed.num_heads}
          onChange={(e) => set({ num_heads: Number(e.target.value) })} />
      </Field>
      <Field label="mlpRatio">
        <input type="number" className={inputCls} min={1} max={8} step={0.5} value={fixed.mlp_ratio}
          onChange={(e) => set({ mlp_ratio: Number(e.target.value) })} />
      </Field>
      <Field label="depth">
        <input type="number" className={inputCls} min={1} max={48} value={fixed.depth}
          onChange={(e) => set({ depth: Number(e.target.value) })} />
      </Field>
      <Field label="文本编码器层数">
        <input type="number" className={inputCls} min={1} max={8} value={fixed.text_depth}
          onChange={(e) => set({ text_depth: Number(e.target.value) })} />
      </Field>
      <Field label="dropoutProb" hint="CFG 文本丢弃概率">
        <input type="number" className={inputCls} min={0} max={0.9} step={0.05} value={fixed.dropout_prob}
          onChange={(e) => set({ dropout_prob: Number(e.target.value) })} />
      </Field>
      <div className="mt-1 rounded-md bg-muted px-3 py-2 text-sm">
        {estError ? (
          <span className="text-destructive">{estError}</span>
        ) : estimate != null ? (
          <>
            参数量 ≈ <span className="font-medium">{(estimate / 1e6).toFixed(1)}M</span>
            <span className="ml-2 text-xs text-muted-foreground">预算 100~300M,16×16 可更小</span>
          </>
        ) : (
          "参数估算中…"
        )}
      </div>
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          取消
        </Button>
        <Button
          disabled={busy || !patchValid || estimate == null}
          onClick={async () => {
            setBusy(true);
            try {
              await onSubmit(name.trim(), fixed);
              onClose();
            } finally {
              setBusy(false);
            }
          }}
        >
          创建
        </Button>
      </div>
    </Dialog>
  );
}

/** 开始训练:临时参数(本次运行有效);起点断点可选结构兼容的任意模型 */
export function TrainModelDialog({
  model,
  onSubmit,
  onClose,
}: {
  model: ModelInfo;
  onSubmit: (temp: TempParams) => Promise<void>;
  onClose: () => void;
}) {
  const t = model.temp ?? {};
  const [temp, setTemp] = useState<TempParams>({
    num_epochs: t.num_epochs ?? 100,
    batch_size: t.batch_size ?? 64,
    num_workers: t.num_workers ?? 0,
    lr: t.lr ?? 3e-4,
    optimizer: t.optimizer ?? "adamw",
    ema_decay: t.ema_decay ?? 0.999,
    save_every: t.save_every ?? 1000,
    ckpt_id: t.ckpt_id ?? null,
    adamw_lr: t.adamw_lr ?? null,
  });
  const [ckpts, setCkpts] = useState<CompatCheckpoint[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    compatibleCheckpoints(model.id).then(setCkpts);
  }, [model.id]);

  const set = (patch: Partial<TempParams>) => setTemp((p) => ({ ...p, ...patch }));

  return (
    <Dialog title={`训练「${model.name}」`} desc="临时参数仅本次运行;断点双权重(原始续训 / EMA 出图)" onClose={onClose}>
      <Field label="优化器" hint="Muon 只作用隐藏层矩阵,嵌入/头部伴随 AdamW;其 lr 量级不同">
        <select
          className={inputCls}
          value={temp.optimizer}
          onChange={(e) => {
            const optimizer = e.target.value as TempParams["optimizer"];
            setTemp((p) => ({ ...p, optimizer, lr: optimizer === "muon" ? 0.02 : 3e-4 }));
          }}
        >
          <option value="adamw">AdamW</option>
          <option value="muon">Muon</option>
        </select>
      </Field>
      <Field label="numEpoch">
        <input type="number" className={inputCls} min={1} value={temp.num_epochs}
          onChange={(e) => set({ num_epochs: Number(e.target.value) })} />
      </Field>
      <Field label="batchSize">
        <input type="number" className={inputCls} min={1} value={temp.batch_size}
          onChange={(e) => set({ batch_size: Number(e.target.value) })} />
      </Field>
      <Field label="lr" hint={temp.optimizer === "muon" ? "Muon 建议 0.01~0.05;嵌入/头部自动 min(3e-4, lr)" : "AdamW 建议 1e-4 ~ 5e-4"}>
        <input type="number" className={inputCls} step="any" min={0} value={temp.lr}
          onChange={(e) => set({ lr: Number(e.target.value) })} />
      </Field>
      <Field label="emaDecay">
        <input type="number" className={inputCls} min={0.9} max={0.9999} step={0.001} value={temp.ema_decay}
          onChange={(e) => set({ ema_decay: Number(e.target.value) })} />
      </Field>
      <Field label="断点间隔 saveEvery" hint="每多少步存一个断点并出探针样图">
        <input type="number" className={inputCls} min={10} value={temp.save_every}
          onChange={(e) => set({ save_every: Number(e.target.value) })} />
      </Field>
      <Field label="numWorker" hint="预留:当前内存装配下不生效">
        <input type="number" className={inputCls} min={0} max={16} value={temp.num_workers}
          onChange={(e) => set({ num_workers: Number(e.target.value) })} />
      </Field>
      <Field label="起点断点 ckpt" hint="换优化器/换训练集时优化器状态与 EMA 按规则重置">
        <select
          className={inputCls + " w-56"}
          value={temp.ckpt_id ?? ""}
          onChange={(e) => set({ ckpt_id: e.target.value === "" ? null : Number(e.target.value) })}
        >
          <option value="">从头训练</option>
          {ckpts.map((c) => (
            <option key={c.checkpoint_id} value={c.checkpoint_id}>
              {c.own ? "" : `[${c.model_name}] `}step {c.step}
              {c.loss != null ? ` (loss ${c.loss.toFixed(4)})` : ""}
            </option>
          ))}
        </select>
      </Field>
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          取消
        </Button>
        <Button
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await onSubmit(temp);
              onClose();
            } finally {
              setBusy(false);
            }
          }}
        >
          开始训练
        </Button>
      </div>
    </Dialog>
  );
}

/** 派生(微调分叉):复制固定参数、选起点断点、目标训练集须同分词器 */
export function DeriveModelDialog({
  modelId,
  onSubmit,
  onClose,
}: {
  modelId: number;
  onSubmit: (ckptId: number, targetSetId: number, name: string) => Promise<void>;
  onClose: () => void;
}) {
  const [ckpts, setCkpts] = useState<CheckpointInfo[]>([]);
  const [targets, setTargets] = useState<TrainingSetInfo[]>([]);
  const [ckptId, setCkptId] = useState<number | null>(null);
  const [targetId, setTargetId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([getModel(modelId), listCheckpoints(modelId), listTrainingSets()]).then(
      ([detail, cks, sets]) => {
        setCkpts(cks);
        setCkptId(cks[cks.length - 1]?.id ?? null);
        const ok = sets.filter(
          (s) => s.locked && s.tokenizer_id === detail.fixed.tokenizer_id,
        );
        setTargets(ok);
        setTargetId(ok.find((s) => s.id === detail.training_set_id)?.id ?? ok[0]?.id ?? null);
      },
    );
  }, [modelId]);

  return (
    <Dialog
      title="派生模型(微调)"
      desc="复制固定参数与起点断点权重;mean/std 按目标训练集重算;新模型出现在目标训练集下,lr 建议降为 1/10"
      onClose={onClose}
    >
      <Field label="起点断点">
        <select className={inputCls + " w-56"} value={ckptId ?? ""} onChange={(e) => setCkptId(Number(e.target.value))}>
          {ckpts.map((c) => (
            <option key={c.id} value={c.id}>
              step {c.step}
              {c.metrics.loss != null ? ` (loss ${c.metrics.loss.toFixed(4)})` : ""}
            </option>
          ))}
        </select>
      </Field>
      <Field label="目标训练集" hint="仅列出锁定且分词器一致的集合">
        <select className={inputCls + " w-56"} value={targetId ?? ""} onChange={(e) => setTargetId(Number(e.target.value))}>
          {targets.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}({s.count} 张)
            </option>
          ))}
        </select>
      </Field>
      <Field label="名称">
        <input className={inputCls} placeholder="留空自动命名" value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      {targets.length === 0 && (
        <div className="text-xs text-destructive">没有同分词器的目标训练集;先复制训练集并借用分词器</div>
      )}
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          取消
        </Button>
        <Button
          disabled={busy || ckptId == null || targetId == null}
          onClick={async () => {
            setBusy(true);
            try {
              await onSubmit(ckptId!, targetId!, name.trim());
              onClose();
            } finally {
              setBusy(false);
            }
          }}
        >
          派生
        </Button>
      </div>
    </Dialog>
  );
}
