import { getSettings, saveSettings } from "@/api/settings";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { Save } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

const MAX_TRAIN = 25;

const textareaCls =
  "h-44 w-full rounded-md border bg-background px-2 py-1.5 text-sm outline-none focus:ring-1 focus:ring-ring";

const splitLines = (text: string) =>
  text.split("\n").map((s) => s.trim()).filter(Boolean);

/** 设置:训练探针词(断点样图正方形网格)+ 出图预填词 */
export default function SettingsPage() {
  const [trainText, setTrainText] = useState("");
  const [genText, setGenText] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<Date | null>(null);

  useEffect(() => {
    getSettings().then((s) => {
      setTrainText(s.train_prompts.join("\n"));
      setGenText(s.gen_prompts.join("\n"));
      setLoaded(true);
    });
  }, []);

  const trainPrompts = useMemo(() => splitLines(trainText), [trainText]);
  const n = trainPrompts.length;
  const side = Math.ceil(Math.sqrt(n));
  const emptyCells = side * side - n;
  const overLimit = n > MAX_TRAIN;

  const save = async () => {
    setSaving(true);
    try {
      const s = await saveSettings({
        train_prompts: trainPrompts,
        gen_prompts: splitLines(genText),
      });
      setTrainText(s.train_prompts.join("\n"));
      setGenText(s.gen_prompts.join("\n"));
      setSavedAt(new Date());
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex h-full items-start justify-center overflow-auto">
      <Card className="flex w-[480px] shrink-0 flex-col gap-4 p-5">
        <h2 className="text-base font-medium">设置</h2>

        <section className="flex flex-col gap-1.5">
          <div className="text-sm">训练时提示词</div>
          <p className="text-xs text-muted-foreground">
            模型断点效果预览(探针样图)的提示词,每行一个,最多 {MAX_TRAIN} 个;
            一词出一张图,拼成正方形网格,末尾不足留空。改动对之后的断点生效。
          </p>
          <textarea
            className={cn(textareaCls, overLimit && "border-destructive focus:ring-destructive")}
            value={trainText}
            onChange={(e) => setTrainText(e.target.value)}
          />
          <div className={cn("text-xs", overLimit ? "text-destructive" : "text-muted-foreground")}>
            {n === 0
              ? "0 个:训练时不生成探针样图"
              : `${n} 个 → ${side}×${side} 网格${emptyCells > 0 ? `,末尾留空 ${emptyCells} 格` : ""}`}
            {overLimit && `,超出上限 ${n - MAX_TRAIN} 个`}
          </div>
        </section>

        <section className="flex flex-col gap-1.5">
          <div className="text-sm">生成时提示词</div>
          <p className="text-xs text-muted-foreground">
            出图页预填的提示词,每行一个,默认为空。
          </p>
          <textarea
            className={textareaCls}
            placeholder={"fire sword\nice shield\ngolden apple"}
            value={genText}
            onChange={(e) => setGenText(e.target.value)}
          />
        </section>

        <div className="flex items-center gap-3">
          <Button onClick={save} disabled={!loaded || saving || overLimit}>
            <Save className="size-4" />
            {saving ? "保存中…" : "保存"}
          </Button>
          {savedAt && (
            <span className="text-xs text-muted-foreground">
              已保存 {savedAt.toLocaleTimeString()}
            </span>
          )}
        </div>
      </Card>
    </div>
  );
}
