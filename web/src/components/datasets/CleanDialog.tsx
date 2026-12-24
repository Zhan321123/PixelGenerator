import { cleanSet } from "@/api/datasets";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useState } from "react";

const RULES: { key: string; label: string; hint: string }[] = [
  { key: "mode", label: "非正常颜色模式", hint: "非 P/RGBA 的图" },
  { key: "name", label: "名称关键词", hint: "overlay/slot/frame/template 等非拼接图,空名跳过" },
  { key: "shape", label: "非方形", hint: "保留方形与方形帧动态条(w, w*n)/(h*n, h)" },
  { key: "gray", label: "冒牌灰度图", hint: "彩色模式但画面纯灰" },
  { key: "solid", label: "纯色图", hint: "有效像素只有一种颜色(含全透明)" },
  { key: "dirty", label: "脏透明修复", hint: "A=0 但 RGB≠0,置零后生成新图,不动原图" },
];

/** 自动清洗对话框:规则勾选 + 名称关键词 */
export default function CleanDialog({
  setId,
  onClose,
}: {
  setId: number;
  onClose: () => void;
}) {
  const [active, setActive] = useState<string[]>(RULES.map((r) => r.key));
  const [keywords, setKeywords] = useState("overlay, slot, frame, template");
  const [submitting, setSubmitting] = useState(false);

  const toggle = (key: string) =>
    setActive((a) => (a.includes(key) ? a.filter((k) => k !== key) : [...a, key]));

  const submit = async () => {
    setSubmitting(true);
    try {
      await cleanSet(
        setId,
        active,
        keywords.split(/[,，]/).map((s) => s.trim()).filter(Boolean)
      );
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
      onClick={onClose}
    >
      <Card className="w-[420px]" onClick={(e) => e.stopPropagation()}>
        <CardHeader>
          <CardTitle className="text-base">自动清洗</CardTitle>
          <CardDescription>
            删除类规则只删索引;脏透明修复生成新图。均不改动原始文件。
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 pb-6">
          {RULES.map((r) => (
            <label key={r.key} className="flex cursor-pointer items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={active.includes(r.key)}
                onChange={() => toggle(r.key)}
              />
              <span>
                {r.label}
                <span className="block text-xs text-muted-foreground">{r.hint}</span>
              </span>
            </label>
          ))}
          {active.includes("name") && (
            <input
              className="h-8 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring"
              value={keywords}
              onChange={(e) => setKeywords(e.target.value)}
              placeholder="关键词,逗号分隔"
            />
          )}
        </CardContent>
        <CardFooterButtons onCancel={onClose} onSubmit={submit} submitting={submitting} activeCount={active.length} />
      </Card>
    </div>
  );
}

function CardFooterButtons({
  onCancel,
  onSubmit,
  submitting,
  activeCount,
}: {
  onCancel: () => void;
  onSubmit: () => void;
  submitting: boolean;
  activeCount: number;
}) {
  return (
    <div className="flex justify-end gap-2 px-6 pb-6">
      <Button variant="outline" onClick={onCancel}>
        取消
      </Button>
      <Button onClick={onSubmit} disabled={submitting || activeCount === 0}>
        开始清洗
      </Button>
    </div>
  );
}
