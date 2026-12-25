import * as gen from "@/api/generate";
import type { GenerationItem } from "@/api/generate";
import { listCheckpoints, listModels, sampleUrl, type CheckpointInfo, type ModelInfo } from "@/api/models";
import { getSettings } from "@/api/settings";
import { listTrainingSets, type TrainingSetInfo } from "@/api/training";
import { ConfirmDialog } from "@/components/common/Dialog";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useTaskDone } from "@/hooks/useTaskDone";
import { useTasksStore } from "@/stores/tasks";
import { Sparkles, Trash2, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

const inputCls =
  "h-8 w-full rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-muted-foreground">{label}</span>
      {children}
    </label>
  );
}

/** 出图:训练集(有模型)→ 模型(有断点)→ 断点 三级选择 + 采样参数;结果真删除 */
export default function GeneratePage() {
  const [sets, setSets] = useState<TrainingSetInfo[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [ckpts, setCkpts] = useState<CheckpointInfo[]>([]);
  const [setId, setSetId] = useState<number | null>(null);
  const [modelId, setModelId] = useState<number | null>(null);
  const [ckptId, setCkptId] = useState<number | null>(null);
  const [promptsText, setPromptsText] = useState("");
  const [count, setCount] = useState(4);
  const [cfg, setCfg] = useState(4.0);
  const [steps, setSteps] = useState(20);
  const [history, setHistory] = useState<GenerationItem[]>([]);
  const [clearOpen, setClearOpen] = useState(false);
  const running = useTasksStore((s) =>
    s.tasks.some((t) => t.kind === "generate" && t.status === "running"),
  );

  useEffect(() => {
    listTrainingSets().then((ss) => {
      const ok = ss.filter((s) => s.model_count > 0);
      setSets(ok);
      setSetId((cur) => (ok.some((s) => s.id === cur) ? cur : (ok[0]?.id ?? null)));
    });
  }, []);
  useEffect(() => {
    if (setId == null) {
      setModels([]);
      setModelId(null);
      return;
    }
    listModels(setId).then((ms) => {
      const ok = ms.filter((m) => m.ckpt_count > 0);
      setModels(ok);
      setModelId(ok[0]?.id ?? null);
    });
  }, [setId]);
  useEffect(() => {
    if (modelId == null) {
      setCkpts([]);
      setCkptId(null);
      return;
    }
    listCheckpoints(modelId).then((cs) => {
      setCkpts(cs);
      setCkptId(cs[cs.length - 1]?.id ?? null); // 默认最新断点
    });
  }, [modelId]);

  const reloadHistory = () => gen.listHistory().then(setHistory);
  useEffect(() => {
    void reloadHistory();
  }, []);
  // 预填设置里的「生成时提示词」(仅进页时,不覆盖后续编辑)
  useEffect(() => {
    getSettings().then((s) => setPromptsText(s.gen_prompts.join("\n")));
  }, []);
  useTaskDone((t) => {
    if (t.kind === "generate") void reloadHistory();
  });

  const batches = useMemo(() => {
    const m = new Map<string, GenerationItem[]>();
    for (const g of history) m.set(g.batch, [...(m.get(g.batch) ?? []), g]);
    return [...m.entries()]; // history 已按 id 倒序,批次插入序即最新在前
  }, [history]);

  const promptCount = promptsText.split("\n").filter((s) => s.trim()).length;
  const selectedCkpt = ckpts.find((c) => c.id === ckptId);

  const submit = async () => {
    const prompts = promptsText.split("\n").map((s) => s.trim()).filter(Boolean);
    if (prompts.length === 0 || ckptId == null) return;
    await gen.startGenerate({
      checkpoint_id: ckptId,
      prompts,
      count_per_prompt: count,
      cfg_scale: cfg,
      steps,
    });
  };

  return (
    <div className="flex h-full gap-4">
      <Card className="flex w-80 shrink-0 flex-col gap-3 self-start p-4">
        <Field label="训练集">
          <select className={inputCls} value={setId ?? ""} onChange={(e) => setSetId(Number(e.target.value))}>
            {sets.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}({s.model_count} 模型)
              </option>
            ))}
          </select>
        </Field>
        <Field label="模型">
          <select className={inputCls} value={modelId ?? ""} onChange={(e) => setModelId(Number(e.target.value))}>
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}({m.ckpt_count} 断点)
              </option>
            ))}
          </select>
        </Field>
        <Field label="断点">
          <select className={inputCls} value={ckptId ?? ""} onChange={(e) => setCkptId(Number(e.target.value))}>
            {ckpts.map((c) => (
              <option key={c.id} value={c.id}>
                step {c.step}
                {c.metrics.loss != null ? ` (loss ${c.metrics.loss.toFixed(4)})` : ""}
              </option>
            ))}
          </select>
        </Field>
        {selectedCkpt?.has_sample && modelId != null && (
          <img
            src={sampleUrl(modelId, selectedCkpt.id)}
            alt="断点探针样图"
            className="w-full rounded-md border"
            style={{ imageRendering: "pixelated" }}
          />
        )}
        <Field label={`提示词(每行一个,共 ${promptCount} 个)`}>
          <textarea
            className="h-28 w-full rounded-md border bg-background px-2 py-1.5 text-sm outline-none focus:ring-1 focus:ring-ring"
            placeholder={"fire sword\nice shield\ngolden apple"}
            value={promptsText}
            onChange={(e) => setPromptsText(e.target.value)}
          />
        </Field>
        <div className="grid grid-cols-3 gap-2">
          <Field label="每词数量">
            <input type="number" className={inputCls} min={1} max={64} value={count}
              onChange={(e) => setCount(Number(e.target.value))} />
          </Field>
          <Field label="cfgScale">
            <input type="number" className={inputCls} min={1} max={30} step={0.5} value={cfg}
              onChange={(e) => setCfg(Number(e.target.value))} />
          </Field>
          <Field label="采样步数">
            <input type="number" className={inputCls} min={1} max={200} value={steps}
              onChange={(e) => setSteps(Number(e.target.value))} />
          </Field>
        </div>
        <Button onClick={submit} disabled={running || ckptId == null || promptCount === 0}>
          <Sparkles className="size-4" />
          {running ? "生成中…" : `生成 ${promptCount * count} 张`}
        </Button>
        {sets.length === 0 && (
          <p className="text-xs text-muted-foreground">还没有可出图的断点,先到「训练」页训一个模型</p>
        )}
      </Card>

      <div className="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto pr-1">
        <div className="flex h-8 shrink-0 items-center justify-between">
          <h3 className="text-sm font-medium text-muted-foreground">生成结果({history.length})</h3>
          {history.length > 0 && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setClearOpen(true)}
            >
              <Trash2 className="size-4" />
              清空
            </Button>
          )}
        </div>
        {batches.map(([batch, items]) => {
          const first = items[0];
          return (
            <section key={batch} className="flex shrink-0 flex-col gap-1.5">
              <div className="text-xs text-muted-foreground">
                {first.model_name} · step {first.step} · cfg {first.cfg_scale} ·{" "}
                {new Date(first.created_at + "Z").toLocaleString()} · {items.length} 张
              </div>
              <div className="flex flex-wrap gap-1.5">
                {items.map((g) => (
                  <div key={g.id} className="group relative">
                    <img
                      src={gen.generationUrl(g.id)}
                      alt={g.prompt}
                      title={g.prompt}
                      className="h-24 w-24 rounded-md border"
                      style={{ imageRendering: "pixelated" }}
                    />
                    <div className="absolute inset-x-0 bottom-0 truncate rounded-b-md bg-black/60 px-1 text-[10px] text-white opacity-0 group-hover:opacity-100">
                      {g.prompt}
                    </div>
                    <button
                      className="absolute right-0.5 top-0.5 hidden rounded bg-black/60 p-0.5 text-white group-hover:block"
                      onClick={async () => {
                        await gen.deleteGeneration(g.id);
                        await reloadHistory();
                      }}
                    >
                      <X className="size-3" />
                    </button>
                  </div>
                ))}
              </div>
            </section>
          );
        })}
        {history.length === 0 && (
          <div className="flex h-40 items-center justify-center text-sm text-muted-foreground">
            生成图只存在这里(不进图片集),删除即真删除
          </div>
        )}
      </div>
      {clearOpen && (
        <ConfirmDialog
          title="清空生成结果"
          desc="清空全部生成结果?真删除,不可恢复。"
          confirmText="清空"
          onConfirm={async () => {
            await gen.clearGenerations();
            await reloadHistory();
          }}
          onClose={() => setClearOpen(false)}
        />
      )}
    </div>
  );
}
