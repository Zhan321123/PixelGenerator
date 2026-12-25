import { imageUrl, type ImageItem } from "@/api/datasets";
import { VirtualScroll } from "@/components/common/virtual-scroll";
import { bgFillStyle } from "@/lib/bg-fill";
import { useSettingsStore } from "@/stores/settings";
import { Search, X } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";

/** 搜索防抖(ms) */
const SEARCH_DEBOUNCE = 300;

function Cell({
  item,
  editable,
  onRename,
  onRemove,
  removeHint,
}: {
  item: ImageItem;
  editable: boolean;
  onRename?: (ref: string, name: string) => void;
  onRemove?: (ref: string) => void;
  removeHint: string;
}) {
  const [editing, setEditing] = useState(false);
  const bgFill = useSettingsStore((s) => s.bgFill);

  const commit = (value: string) => {
    setEditing(false);
    if (value !== item.name) onRename?.(item.ref, value);
  };

  return (
    <div className="group relative flex h-full flex-col gap-1 rounded-md border p-1.5">
      {onRemove && !item.referenced && (
        <button
          className="absolute right-1 top-1 z-10 hidden rounded-sm bg-background/80 p-0.5 text-muted-foreground hover:text-destructive group-hover:block"
          title={removeHint}
          onClick={() => onRemove(item.ref)}
        >
          <X className="size-3.5" />
        </button>
      )}
      <div
        className="relative flex min-h-16 flex-1 items-center justify-center overflow-hidden rounded-sm"
        style={bgFillStyle(bgFill)}
      >
        {/* 最低 64×64 显示,小图放大保持像素感 */}
        <img
          src={imageUrl(item.ref)}
          alt={item.name}
          loading="lazy"
          className="max-h-full max-w-full min-h-16 min-w-16 object-contain [image-rendering:pixelated]"
        />
        <span className="absolute bottom-0.5 right-0.5 rounded bg-black/55 px-1 text-[10px] leading-4 text-white">
          {item.width}×{item.height}
        </span>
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

/** 图片网格:虚拟滚动 + 顶部防抖搜索(服务端过滤) */
export default function ImageGridView({
  fetchPage,
  refreshKey,
  editable,
  onRename,
  onRemove,
  removeHint = "删除(仅删索引)",
  emptyHint,
  actions,
  hideTotal,
}: {
  /** 分页取数(含搜索词);返回过滤后的 total 与本页 items */
  fetchPage: (offset: number, limit: number, q: string) => Promise<{ total: number; items: ImageItem[] }>;
  /** 内容版本号:外部增删改后自增,网格据此重取 */
  refreshKey: number;
  editable: boolean;
  onRename?: (ref: string, name: string) => void;
  /** 传即显示删除钮;item.referenced(留存集被引用)时隐藏 */
  onRemove?: (ref: string) => void;
  /** 删除钮悬停提示 */
  removeHint?: string;
  emptyHint: string;
  /** 搜索行右侧操作区 */
  actions?: ReactNode;
  /** 隐藏搜索行总数(外部已展示数量时) */
  hideTotal?: boolean;
}) {
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  const [total, setTotal] = useState<number | null>(null);

  // 防抖后生效搜索词
  useEffect(() => {
    const t = setTimeout(() => setQ(input.trim()), SEARCH_DEBOUNCE);
    return () => clearTimeout(t);
  }, [input]);

  // 搜索词/集切换/内容变更 → 重取总数
  useEffect(() => {
    let alive = true;
    fetchPage(0, 1, q)
      .then((r) => {
        if (alive) setTotal(r.total);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [fetchPage, q, refreshKey]);

  // q/refreshKey 变化使 fetchRange 换身份 → PageCache 重建重取
  const fetchRange = useCallback(
    (start: number, count: number) => fetchPage(start, count, q).then((r) => r.items),
    [fetchPage, q, refreshKey]
  );

  const renderItem = useCallback(
    (item: ImageItem | undefined) =>
      item ? (
        <Cell key={item.ref} item={item} editable={editable} onRename={onRename} onRemove={onRemove} removeHint={removeHint} />
      ) : (
        <div className="h-full w-full animate-pulse rounded-md bg-muted/60" />
      ),
    [editable, onRename, onRemove, removeHint]
  );

  return (
    <div className="flex h-full min-h-0 flex-col gap-2">
      <div className="flex shrink-0 items-center gap-2">
        <div className="relative w-56">
          <Search className="absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            className="h-8 w-full rounded-md border bg-background pl-7 pr-2 text-sm outline-none focus:ring-1 focus:ring-ring"
            placeholder="搜索名称…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
        </div>
        {!hideTotal && (
          <span className="text-xs text-muted-foreground">
            {total !== null && `共 ${total} 张`}
          </span>
        )}
        {actions && <div className="ml-auto flex gap-2">{actions}</div>}
      </div>
      <div className="min-h-0 flex-1">
        {total === null ? (
          <div className="h-full animate-pulse rounded-md bg-muted/60" />
        ) : total === 0 ? (
          <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
            {q ? `无匹配「${q}」的图片` : emptyHint}
          </div>
        ) : (
          <VirtualScroll
            mode="grid"
            total={total}
            fetchRange={fetchRange}
            renderItem={renderItem}
            cellSize={{ width: 112, height: 132 }}
          />
        )}
      </div>
    </div>
  );
}
