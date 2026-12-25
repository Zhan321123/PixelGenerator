import { useEffect, useMemo, useReducer, useSyncExternalStore } from "react";
import type { KeyboardEvent, RefObject } from "react";

import { PageCache } from "./page-cache";
import { SCROLLBAR_GUTTER } from "./scrollbar";

export type VirtualMode = "vertical" | "horizontal" | "grid";

export interface VirtualWindowOptions<T> {
  mode: VirtualMode;
  total: number;
  fetchRange: (start: number, count: number) => Promise<T[]>;
  /** 容器元素引用（由调用方创建；不把 ref 塞进返回值，避免 hooks lint 的渲染期访问告警） */
  containerRef: RefObject<HTMLDivElement | null>;
  /** 单元格参考尺寸（px）：vertical 用 height，horizontal 用 width，grid 两者都用 */
  cellSize?: { width?: number; height?: number };
  /** 每页数据条数（缓存与请求粒度） */
  pageSize?: number;
  /** 缓存页数上限，超出按 LRU 淘汰 */
  maxPages?: number;
}

interface WindowState {
  firstLine: number;
  lineCount: number;
  itemsPerLine: number;
}

type WindowAction =
  | { type: "scrollBy"; lines: number; total: number }
  | { type: "scrollTo"; line: number; total: number }
  | { type: "resize"; lineCount: number; itemsPerLine: number; total: number }
  | { type: "clamp"; total: number };

/** 首行合法区间：[0, 总行数 - 可见行数] */
function clampLine(line: number, lineCount: number, itemsPerLine: number, total: number) {
  const maxFirst = Math.max(0, Math.ceil(total / itemsPerLine) - lineCount);
  return Math.min(Math.max(0, line), maxFirst);
}

function windowReducer(state: WindowState, action: WindowAction): WindowState {
  switch (action.type) {
    case "scrollBy": {
      const firstLine = clampLine(
        state.firstLine + action.lines,
        state.lineCount,
        state.itemsPerLine,
        action.total
      );
      return firstLine === state.firstLine ? state : { ...state, firstLine };
    }
    case "scrollTo": {
      const firstLine = clampLine(action.line, state.lineCount, state.itemsPerLine, action.total);
      return firstLine === state.firstLine ? state : { ...state, firstLine };
    }
    case "resize": {
      // 锚定首格索引换算到新列数下的行首，行列数变化时内容不跳动
      const anchor = state.firstLine * state.itemsPerLine;
      const firstLine = clampLine(
        Math.floor(anchor / action.itemsPerLine),
        action.lineCount,
        action.itemsPerLine,
        action.total
      );
      if (
        firstLine === state.firstLine &&
        action.lineCount === state.lineCount &&
        action.itemsPerLine === state.itemsPerLine
      ) {
        return state;
      }
      return { firstLine, lineCount: action.lineCount, itemsPerLine: action.itemsPerLine };
    }
    case "clamp": {
      const firstLine = clampLine(state.firstLine, state.lineCount, state.itemsPerLine, action.total);
      return firstLine === state.firstLine ? state : { ...state, firstLine };
    }
  }
}

/** 滚轮累积多少物理像素折算为滚动一行 */
const WHEEL_PX_PER_LINE = 50;

export function useVirtualWindow<T>(options: VirtualWindowOptions<T>) {
  const { mode, total, fetchRange, containerRef, pageSize = 100, maxPages = 30 } = options;
  const cellW = options.cellSize?.width ?? (mode === "horizontal" ? 128 : 160);
  const cellH = options.cellSize?.height ?? (mode === "grid" ? 160 : 56);

  const cache = useMemo(
    () => new PageCache<T>({ pageSize, maxPages, total, fetchRange }),
    [pageSize, maxPages, total, fetchRange]
  );

  const [state, dispatch] = useReducer(windowReducer, {
    firstLine: 0,
    lineCount: 1,
    itemsPerLine: 1,
  });

  // 容器尺寸 → 行列数（observe 后立即回调一次）
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const { width, height } = entry.contentRect;
      dispatch({
        type: "resize",
        lineCount: Math.max(1, Math.floor(mode === "horizontal" ? width / cellW : height / cellH)),
        // grid 模式的滚动条占独立 gutter（flex 分行，不遮挡格子），测列数时宽度扣除
        itemsPerLine: mode === "grid" ? Math.max(1, Math.floor((width - SCROLLBAR_GUTTER) / cellW)) : 1,
        total,
      });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [mode, cellW, cellH, total, containerRef]);

  // React 的 onWheel 是 passive 无法 preventDefault，必须原生监听
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    let acc = 0;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      acc += e.deltaY * (e.deltaMode === 1 ? 33 : 1); // deltaMode 1 = 行（Firefox）
      const lines = Math.trunc(acc / WHEEL_PX_PER_LINE);
      if (lines !== 0) {
        acc -= lines * WHEEL_PX_PER_LINE;
        dispatch({ type: "scrollBy", lines, total });
      }
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [total, containerRef]);

  const startIndex = state.firstLine * state.itemsPerLine;
  const visibleCount = state.lineCount * state.itemsPerLine;
  const rangeCount = Math.max(0, Math.min(visibleCount, total - startIndex));

  // 窗口平移 → 缓存补缺页；滚动本身永远不发请求
  useEffect(() => {
    cache.ensureRange(startIndex, rangeCount);
  }, [cache, startIndex, rangeCount]);

  // total 变化后当前首行可能越界，重新夹取
  useEffect(() => {
    dispatch({ type: "clamp", total });
  }, [total]);

  const items = useSyncExternalStore(cache.subscribe, () => cache.getRange(startIndex, rangeCount));

  const scrollTo = (line: number) => dispatch({ type: "scrollTo", line, total });

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const page = state.lineCount;
    let lines: number | null = null;
    if (e.key === "Home") lines = -state.firstLine;
    else if (e.key === "End") lines = Number.MAX_SAFE_INTEGER;
    else if (e.key === "PageDown") lines = page;
    else if (e.key === "PageUp") lines = -page;
    else if (mode === "horizontal" && e.key === "ArrowRight") lines = 1;
    else if (mode === "horizontal" && e.key === "ArrowLeft") lines = -1;
    else if (mode !== "horizontal" && e.key === "ArrowDown") lines = 1;
    else if (mode !== "horizontal" && e.key === "ArrowUp") lines = -1;
    if (lines === null) return;
    e.preventDefault();
    dispatch({ type: "scrollBy", lines, total });
  };

  return {
    items,
    firstLine: state.firstLine,
    lineCount: state.lineCount,
    itemsPerLine: state.itemsPerLine,
    startIndex,
    visibleCount,
    totalLines: Math.ceil(total / state.itemsPerLine),
    scrollTo,
    onKeyDown,
  };
}
