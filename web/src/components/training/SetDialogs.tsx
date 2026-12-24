import { listSets, type ImageSetInfo } from "@/api/datasets";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useEffect, useState } from "react";

function SetCheckboxes({
  sets,
  selected,
  onToggle,
}: {
  sets: ImageSetInfo[];
  selected: Set<number>;
  onToggle: (id: number) => void;
}) {
  const pickable = sets.filter((s) => s.kind !== "all");
  if (pickable.length === 0)
    return <div className="text-sm text-muted-foreground">没有可选图片集,先到「数据集」页导入</div>;
  return (
    <div className="flex max-h-56 flex-col gap-1 overflow-auto">
      {pickable.map((s) => (
        <label key={s.id} className="flex cursor-pointer items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={selected.has(s.id)}
            onChange={() => onToggle(s.id)}
          />
          <span className="min-w-0 flex-1 truncate">{s.name}</span>
          <span className="text-xs text-muted-foreground">{s.count} 张</span>
        </label>
      ))}
    </div>
  );
}

function useImageSets() {
  const [sets, setSets] = useState<ImageSetInfo[]>([]);
  useEffect(() => {
    listSets().then(setSets);
  }, []);
  return sets;
}

function useToggleSet() {
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const toggle = (id: number) =>
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  return [selected, toggle] as const;
}

/** 新建训练集:命名 + 勾选来源图片集 */
export function CreateSetDialog({
  onSubmit,
  onClose,
}: {
  onSubmit: (name: string, ids: number[]) => Promise<void>;
  onClose: () => void;
}) {
  const sets = useImageSets();
  const [selected, toggle] = useToggleSet();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      await onSubmit(name.trim(), [...selected]);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={onClose}>
      <Card className="w-[420px]" onClick={(e) => e.stopPropagation()}>
        <CardHeader>
          <CardTitle className="text-base">新建训练集</CardTitle>
          <CardDescription>复制所选图片集的图片索引,之后与图片集互不影响</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 pb-6">
          <input
            className="h-8 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring"
            placeholder="训练集名称"
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoFocus
          />
          <SetCheckboxes sets={sets} selected={selected} onToggle={toggle} />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={onClose}>
              取消
            </Button>
            <Button onClick={submit} disabled={busy || !name.trim() || selected.size === 0}>
              创建
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

/** 追加图片集:勾选后并入当前训练集 */
export function MergeSetsDialog({
  onSubmit,
  onClose,
}: {
  onSubmit: (ids: number[]) => Promise<void>;
  onClose: () => void;
}) {
  const sets = useImageSets();
  const [selected, toggle] = useToggleSet();
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      await onSubmit([...selected]);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={onClose}>
      <Card className="w-[420px]" onClick={(e) => e.stopPropagation()}>
        <CardHeader>
          <CardTitle className="text-base">追加图片集</CardTitle>
          <CardDescription>重复图片按像素哈希去重,先到先得保留名字</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 pb-6">
          <SetCheckboxes sets={sets} selected={selected} onToggle={toggle} />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={onClose}>
              取消
            </Button>
            <Button onClick={submit} disabled={busy || selected.size === 0}>
              合并
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
