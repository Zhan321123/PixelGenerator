import { imageUrl, type ImageItem } from "@/api/datasets";
import { X } from "lucide-react";
import { useState } from "react";

/** 透明背景棋盘格 */
const CHECKERBOARD =
  "repeating-conic-gradient(var(--color-muted) 0% 25%, transparent 0% 50%) 0 0 / 12px 12px";

function Cell({
  item,
  editable,
  onRename,
  onRemove,
}: {
  item: ImageItem;
  editable: boolean;
  onRename?: (ref: string, name: string) => void;
  onRemove?: (ref: string) => void;
}) {
  const [editing, setEditing] = useState(false);

  const commit = (value: string) => {
    setEditing(false);
    if (value !== item.name) onRename?.(item.ref, value);
  };

  return (
    <div className="group relative flex flex-col items-center gap-1 rounded-md border p-2">
      {editable && onRemove && (
        <button
          className="absolute right-1 top-1 hidden rounded-sm bg-background/80 p-0.5 text-muted-foreground hover:text-destructive group-hover:block"
          title="删除(仅删索引)"
          onClick={() => onRemove(item.ref)}
        >
          <X className="size-3.5" />
        </button>
      )}
      <div className="flex size-16 items-center justify-center" style={{ background: CHECKERBOARD }}>
        <img
          src={imageUrl(item.ref)}
          alt={item.name}
          loading="lazy"
          className="max-h-16 max-w-16 [image-rendering:pixelated]"
        />
      </div>
      {editing && editable ? (
        <input
          className="h-5 w-full rounded-sm border px-1 text-center text-xs outline-none focus:ring-1 focus:ring-ring"
          defaultValue={item.name}
          autoFocus
          onFocus={(e) => e.target.select()}
          onBlur={(e) => commit(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit(e.currentTarget.value);
            if (e.key === "Escape") setEditing(false);
          }}
        />
      ) : (
        <div
          className="w-full cursor-text truncate text-center text-xs text-muted-foreground"
          title={editable ? `${item.name}(点击改名)` : item.name}
          onClick={() => editable && onRename && setEditing(true)}
        >
          {item.name || "(未命名)"}
        </div>
      )}
    </div>
  );
}

/** 图片网格(纯展示组件):暂只显示前 50 张,虚拟滚动后续 */
export default function ImageGridView({
  items,
  total,
  editable,
  onRename,
  onRemove,
  emptyHint,
}: {
  items: ImageItem[];
  total: number;
  editable: boolean;
  onRename?: (ref: string, name: string) => void;
  onRemove?: (ref: string) => void;
  emptyHint: string;
}) {
  if (items.length === 0)
    return (
      <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
        {emptyHint}
      </div>
    );

  return (
    <div className="flex h-full min-h-0 flex-col gap-2">
      <div className="grid flex-none grid-cols-[repeat(auto-fill,minmax(96px,1fr))] gap-2 overflow-auto">
        {items.map((i) => (
          <Cell key={i.ref} item={i} editable={editable} onRename={onRename} onRemove={onRemove} />
        ))}
      </div>
      <div className="shrink-0 text-xs text-muted-foreground">
        共 {total} 张{total > items.length ? `,暂显示前 ${items.length} 张` : ""}
      </div>
    </div>
  );
}
