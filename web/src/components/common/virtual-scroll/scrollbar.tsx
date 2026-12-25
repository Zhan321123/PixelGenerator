import { useEffect, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";

import { cn } from "@/lib/utils";

/** 滚动条在布局中的独立占位（px）：轨道 8 + 与格子的间隔 8，grid 列数测量需扣除 */
export const SCROLLBAR_GUTTER = 16;

interface ScrollbarProps {
  orientation: "vertical" | "horizontal";
  /** 已提交的首行 */
  line: number;
  lineCount: number;
  totalLines: number;
  /** 拖拽停止多久后提交滚动（内容防抖），默认 150ms */
  debounceMs?: number;
  /** 拖拽气泡文本，参数为当前指向的首行 */
  label?: (line: number) => string;
  onScrollTo: (line: number) => void;
}

/** 滚动条最小占比（%），防止百万行时滑块过小 */
const MIN_THUMB_PCT = 8;

export function Scrollbar({
  orientation,
  line,
  lineCount,
  totalLines,
  debounceMs = 150,
  label,
  onScrollTo,
}: ScrollbarProps) {
  const vertical = orientation === "vertical";
  const maxLine = Math.max(0, totalLines - lineCount);
  /** 拖拽中的目标首行（未提交），null = 未拖拽 */
  const [dragLine, setDragLine] = useState<number | null>(null);

  const trackRef = useRef<HTMLDivElement>(null);
  const grabOffsetRef = useRef(0);
  const latestLineRef = useRef(0);
  const timerRef = useRef(0);

  useEffect(() => () => window.clearTimeout(timerRef.current), []);

  // 无需滚动时轨道仍占位（避免布局抖动），仅隐藏滑块
  const thumbPct =
    maxLine === 0 ? 100 : Math.max(MIN_THUMB_PCT, Math.min(100, (lineCount / totalLines) * 100));
  const shownLine = dragLine ?? line;
  const offsetPct = maxLine === 0 ? 0 : (shownLine / maxLine) * (100 - thumbPct);

  /** 指针位置 → 目标首行 */
  const lineAt = (clientPos: number) => {
    const rect = trackRef.current!.getBoundingClientRect();
    const len = vertical ? rect.height : rect.width;
    const thumbLen = (thumbPct / 100) * len;
    const pos = (vertical ? clientPos - rect.top : clientPos - rect.left) - grabOffsetRef.current;
    return Math.min(Math.max(0, (pos / (len - thumbLen)) * maxLine), maxLine);
  };

  const commitLater = () => {
    window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => onScrollTo(Math.round(latestLineRef.current)), debounceMs);
  };

  const onThumbPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    const rect = e.currentTarget.getBoundingClientRect();
    grabOffsetRef.current = vertical ? e.clientY - rect.top : e.clientX - rect.left;
    latestLineRef.current = shownLine;
    setDragLine(shownLine);
  };

  const onPointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (dragLine === null) return;
    const next = lineAt(vertical ? e.clientY : e.clientX);
    latestLineRef.current = next;
    setDragLine(next); // thumb 实时跟随
    commitLater(); // 内容防抖提交
  };

  const endDrag = () => {
    if (dragLine === null) return;
    window.clearTimeout(timerRef.current);
    onScrollTo(Math.round(latestLineRef.current));
    setDragLine(null);
  };

  const onTrackPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (maxLine === 0) return;
    // 点击轨道：朝点击方向翻一页
    const rect = trackRef.current!.getBoundingClientRect();
    const len = vertical ? rect.height : rect.width;
    const thumbStart = (shownLine / maxLine) * (len - (thumbPct / 100) * len);
    const pos = vertical ? e.clientY - rect.top : e.clientX - rect.left;
    onScrollTo(shownLine + (pos < thumbStart ? -lineCount : lineCount));
  };

  const dragging = dragLine !== null;
  const thumbStyle = vertical
    ? { height: `${thumbPct}%`, top: `${offsetPct}%` }
    : { width: `${thumbPct}%`, left: `${offsetPct}%` };
  const bubblePos = `${offsetPct + thumbPct / 2}%`;

  return (
    <div
      ref={trackRef}
      onPointerDown={onTrackPointerDown}
      className={cn(
        "relative z-10 shrink-0 touch-none select-none rounded-full",
        vertical ? "w-2" : "h-2",
        maxLine === 0 ? "bg-transparent" : "bg-muted/70"
      )}
    >
      {maxLine > 0 && (
        <div
          onPointerDown={onThumbPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
          className={cn(
            "absolute rounded-full bg-muted-foreground/40 hover:bg-muted-foreground/60",
            vertical ? "w-full" : "h-full",
            dragging && "bg-muted-foreground/60"
          )}
          style={thumbStyle}
        />
      )}
      {dragging && label && (
        <div
          className={cn(
            "absolute rounded-md border bg-popover px-2 py-1 text-xs whitespace-nowrap text-popover-foreground shadow-md",
            vertical ? "right-3 -translate-y-1/2" : "bottom-3 -translate-x-1/2"
          )}
          style={vertical ? { top: bubblePos } : { left: bubblePos }}
        >
          {label(Math.round(shownLine))}
        </div>
      )}
    </div>
  );
}
