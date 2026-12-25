import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useState } from "react";

export const inputCls =
  "h-7 w-28 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring";

/** 表单行:左标签右控件;note 常显在标签旁(约束等),hint 悬停提示 */
export function Field({
  label,
  note,
  hint,
  children,
}: {
  label: string;
  note?: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex items-center justify-between gap-3 text-sm" title={hint}>
      <span className="flex min-w-0 items-baseline gap-1.5">
        <span className="shrink-0 text-muted-foreground">{label}</span>
        {note && <span className="text-xs leading-tight text-muted-foreground/60">{note}</span>}
      </span>
      {children}
    </label>
  );
}

/** 轻量模态框:默认点遮罩不关闭(防输入丢失);仅无输入框的弹窗传 closeOnOverlay */
export default function Dialog({
  title,
  desc,
  onClose,
  closeOnOverlay = false,
  children,
}: {
  title: string;
  desc: string;
  onClose: () => void;
  closeOnOverlay?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
      onClick={closeOnOverlay ? onClose : undefined}
    >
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

/** 确认弹窗:仅取消/确认,无输入故点遮罩可关闭 */
export function ConfirmDialog({
  title,
  desc,
  confirmText = "确认",
  onConfirm,
  onClose,
}: {
  title: string;
  desc: string;
  confirmText?: string;
  onConfirm: () => void | Promise<void>;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Dialog title={title} desc={desc} onClose={onClose} closeOnOverlay>
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          取消
        </Button>
        <Button
          variant="destructive"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await onConfirm();
              onClose();
            } finally {
              setBusy(false);
            }
          }}
        >
          {confirmText}
        </Button>
      </div>
    </Dialog>
  );
}

/** 单输入弹窗:命名等场景;含输入框,点遮罩不关闭,Enter 提交 */
export function InputDialog({
  title,
  desc,
  initial = "",
  placeholder,
  submitText = "确定",
  onSubmit,
  onClose,
}: {
  title: string;
  desc: string;
  initial?: string;
  placeholder?: string;
  submitText?: string;
  onSubmit: (value: string) => void | Promise<void>;
  onClose: () => void;
}) {
  const [value, setValue] = useState(initial);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const v = value.trim();
    if (!v || busy) return;
    setBusy(true);
    try {
      await onSubmit(v);
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title={title} desc={desc} onClose={onClose}>
      <input
        className="h-8 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring"
        placeholder={placeholder}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && submit()}
        autoFocus
      />
      <div className="mt-2 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>
          取消
        </Button>
        <Button disabled={busy || !value.trim()} onClick={submit}>
          {submitText}
        </Button>
      </div>
    </Dialog>
  );
}
