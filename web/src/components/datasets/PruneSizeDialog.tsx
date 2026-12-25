import { pruneSize } from "@/api/datasets";
import Dialog, { Field, inputCls } from "@/components/common/Dialog";
import { Button } from "@/components/ui/button";
import { useState } from "react";

/** 删除非特定尺寸:保留 s×s 及一边恰为 s、宽高均为 s 整数倍的图(s×ns/ns×s),其余删索引 */
export default function PruneSizeDialog({
  setId,
  onClose,
  onPruned,
}: {
  setId: number;
  onClose: () => void;
  /** 删除成功后通知父级刷新列表与网格 */
  onPruned: () => void;
}) {
  const [size, setSize] = useState("16");
  const [busy, setBusy] = useState(false);
  const [removed, setRemoved] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const parsed = Number(size);
  const valid = Number.isInteger(parsed) && parsed > 0;

  const submit = async () => {
    if (!valid || busy) return;
    setBusy(true);
    setError(null);
    try {
      const r = await pruneSize(setId, parsed);
      setRemoved(r.removed);
      onPruned();
    } catch (e) {
      setError(
        (e as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
          "删除失败"
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      title="删除非特定尺寸"
      desc="保留 s×s 及一边恰为 s、宽高均为 s 整数倍的图(s×ns/ns×s 动态条),其余从本集删除,仅删索引。例:s=16 保留 16×16/32×16/16×48,删除 32×32/16×18/8×8。"
      onClose={onClose}
    >
      {removed === null ? (
        <>
          <Field label="特定尺寸 s(px)">
            <input
              className={inputCls}
              value={size}
              onChange={(e) => setSize(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submit()}
              autoFocus
            />
          </Field>
          {error && <div className="text-xs text-destructive">{error}</div>}
          <div className="mt-2 flex justify-end gap-2">
            <Button variant="outline" onClick={onClose}>
              取消
            </Button>
            <Button variant="destructive" disabled={!valid || busy} onClick={submit}>
              删除
            </Button>
          </div>
        </>
      ) : (
        <>
          <div className="text-sm">
            已删除 {removed} 张(仅删索引,原图仍留存于「所有图片」)。
          </div>
          <div className="mt-2 flex justify-end">
            <Button onClick={onClose}>完成</Button>
          </div>
        </>
      )}
    </Dialog>
  );
}
