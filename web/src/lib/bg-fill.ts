import type { CSSProperties } from "react";

/** 透明像素背景填充:小网格 1px / 大网格 8px 交替,或纯色 */
export type BgFill = "grid1" | "grid8" | "white" | "black";

export const BG_FILL_OPTIONS: { value: BgFill; label: string }[] = [
  { value: "grid1", label: "小网格" },
  { value: "grid8", label: "大网格" },
  { value: "white", label: "白色" },
  { value: "black", label: "黑色" },
];

/** 交替周期 2×cell 的棋盘格(conic 四象限两色) */
const checker = (cell: number) =>
  `repeating-conic-gradient(var(--color-muted) 0% 25%, transparent 0% 50%) 0 0 / ${cell * 2}px ${cell * 2}px`;

export function bgFillStyle(fill: BgFill): CSSProperties {
  switch (fill) {
    case "grid1":
      return { background: checker(1) };
    case "grid8":
      return { background: checker(8) };
    case "white":
      return { background: "#ffffff" };
    case "black":
      return { background: "#000000" };
  }
}
