import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const inputCls =
  "h-7 w-28 rounded-md border bg-background px-2 text-sm outline-none focus:ring-1 focus:ring-ring";

/** 表单行:左标签右控件,hint 悬停提示 */
export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="flex items-center justify-between gap-3 text-sm" title={hint}>
      <span className="shrink-0 text-muted-foreground">{label}</span>
      {children}
    </label>
  );
}

/** 轻量模态框:点遮罩关闭 */
export default function Dialog({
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
