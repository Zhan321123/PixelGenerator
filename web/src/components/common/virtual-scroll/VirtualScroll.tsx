import { useEffect, useRef } from "react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

import { Scrollbar } from "./scrollbar";
import { useVirtualWindow } from "./use-virtual-window";
import type { VirtualMode } from "./use-virtual-window";

export interface VirtualScrollProps<T> {
  /** vertical = 1×n 竖向，horizontal = m×1 横向，grid = x×y 阵列 */
  mode: VirtualMode;
  /** 数据总条数（后端计数接口给出），用于滚动条映射 */
  total: number;
  /** 后端分页接口：取 [start, start+count) */
  fetchRange: (start: number, count: number) => Promise<T[]>;
  /** item 为 undefined 表示该格仍在加载，应渲染占位 */
  renderItem: (item: T | undefined, index: number) => ReactNode;
  cellSize?: { width?: number; height?: number };
  pageSize?: number;
  maxPages?: number;
  /** 滚动条拖拽停止多久后提交窗口（内容防抖），默认 150ms */
  debounceMs?: number;
  className?: string;
  /** 窗口范围变化回调：[start, end) */
  onRangeChange?: (start: number, end: number) => void;
}

export function VirtualScroll<T>(props: VirtualScrollProps<T>) {
  const { mode, total, renderItem, className, debounceMs, onRangeChange } = props;
  const containerRef = useRef<HTMLDivElement>(null);
  const win = useVirtualWindow<T>({ ...props, containerRef });

  useEffect(() => {
    onRangeChange?.(win.startIndex, Math.min(total, win.startIndex + win.visibleCount));
  }, [onRangeChange, win.startIndex, win.visibleCount, total]);

  // 拖拽气泡：目标窗口的数据范围（1 起）
  const label = (line: number) =>
    `${line * win.itemsPerLine + 1} – ${Math.min(total, (line + win.lineCount) * win.itemsPerLine)}`;

  // 格子按位置复用（key=i），窗口平移时只换内容不重建 DOM
  const cells: ReactNode[] = [];
  for (let i = 0; i < win.visibleCount; i++) {
    cells.push(
      <div key={i} className="min-h-0 min-w-0 overflow-hidden">
        {i < win.items.length ? renderItem(win.items[i], win.startIndex + i) : null}
      </div>
    );
  }

  const gridStyle =
    mode === "grid"
      ? {
          gridTemplateColumns: `repeat(${win.itemsPerLine}, minmax(0, 1fr))`,
          gridTemplateRows: `repeat(${win.lineCount}, minmax(0, 1fr))`,
        }
      : mode === "horizontal"
        ? { gridTemplateColumns: `repeat(${win.lineCount}, minmax(0, 1fr))` }
        : { gridTemplateRows: `repeat(${win.lineCount}, minmax(0, 1fr))` };

  return (
    <div
      ref={containerRef}
      tabIndex={0}
      onKeyDown={(e) => {
        // 格子内嵌输入框（改名等）时不拦截按键
        if ((e.target as HTMLElement).closest("input, textarea")) return;
        win.onKeyDown(e);
      }}
      className={cn(
        "flex h-full w-full gap-2 overflow-hidden outline-none focus-visible:ring-2 focus-visible:ring-ring",
        mode === "horizontal" && "flex-col",
        className
      )}
    >
      <div className="grid min-h-0 min-w-0 flex-1 gap-2" style={gridStyle}>
        {cells}
      </div>
      <Scrollbar
        orientation={mode === "horizontal" ? "horizontal" : "vertical"}
        line={win.firstLine}
        lineCount={win.lineCount}
        totalLines={win.totalLines}
        debounceMs={debounceMs}
        label={label}
        onScrollTo={win.scrollTo}
      />
    </div>
  );
}
