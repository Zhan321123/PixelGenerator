import { cancelTask } from "@/api/datasets";
import { Card } from "@/components/ui/card";
import { useTasksStore } from "@/stores/tasks";
import { Square, X } from "lucide-react";
import { useState } from "react";

const RESULT_LABELS: Record<string, string> = {
  scanned: "扫描",
  mode: "颜色模式",
  name: "名称",
  shape: "非方形",
  gray: "灰度图",
  solid: "纯色图",
  dirty: "脏透明修复",
  removed: "清理",
  orphan_files: "孤儿文件",
  steps: "步数",
  kept: "训练图",
  generated: "生成图",
};

function resultText(task: { result: Record<string, unknown> | null }): string {
  if (!task.result) return "";
  return Object.entries(task.result)
    .filter(([, v]) => typeof v === "number" && v > 0)
    .map(([k, v]) => `${RESULT_LABELS[k] ?? k} ${v}`)
    .join(" · ");
}

/** 任务进度浮条(全局,挂在 AppLayout):运行中显示进度条与取消,结束显示结果摘要 */
export default function TasksBar() {
  const tasks = useTasksStore((s) => s.tasks);
  const [dismissed, setDismissed] = useState<Set<string>>(new Set());

  const visible = tasks.filter((t) => !dismissed.has(t.id));
  if (visible.length === 0) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2">
      {visible.map((t) => (
        <Card key={t.id} className="gap-2 p-3 text-sm">
          <div className="flex items-center justify-between gap-2">
            <span className="min-w-0 flex-1 truncate font-medium">{t.label}</span>
            {t.status === "running" && (
              <button
                className="shrink-0 text-muted-foreground hover:text-foreground"
                title="取消任务(训练会在落最终断点后停止)"
                onClick={() => cancelTask(t.id)}
              >
                <Square className="size-3.5" />
              </button>
            )}
            <button
              className="shrink-0 text-muted-foreground hover:text-foreground"
              onClick={() => setDismissed((s) => new Set(s).add(t.id))}
            >
              <X className="size-3.5" />
            </button>
          </div>
          {t.status === "running" && (
            <>
              <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full bg-primary transition-all"
                  style={{ width: t.total > 0 ? `${(t.progress / t.total) * 100}%` : "30%" }}
                />
              </div>
              <div className="truncate text-xs text-muted-foreground">
                {t.total > 0 ? `${t.progress}/${t.total} ` : ""}
                {t.message}
              </div>
            </>
          )}
          {t.status === "done" && (
            <div className="text-xs text-muted-foreground">{resultText(t) || "完成"}</div>
          )}
          {t.status === "canceled" && (
            <div className="text-xs text-muted-foreground">
              已取消{resultText(t) ? ` · ${resultText(t)}` : ""}
            </div>
          )}
          {t.status === "error" && (
            <div className="max-h-20 overflow-auto whitespace-pre-wrap text-xs text-destructive">
              {t.error}
            </div>
          )}
        </Card>
      ))}
    </div>
  );
}
