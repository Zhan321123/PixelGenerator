import { bisector, extent, line as shapeLine, scaleLinear } from "d3";
import { useMemo, useState } from "react";

// 迷你折线图:viewBox 定宽,外层 w-full 缩放;顶部标题行,min/mid/max 三条网格线
const W = 560;
const H = 64;
/** 绘图区内边距,外部对齐底部标签等需与此保持一致 */
export const LINE_PAD = { left: 46, right: 6, top: 14, bottom: 14 } as const;

interface LineChartProps<T> {
  data: T[];
  x: (d: T) => number;
  y: (d: T) => number;
  label: string;
  format: (v: number) => string;
  color?: string;
  /** 受控悬停索引(多图联动时与 onHoverChange 一起传);不传则内部自管 */
  hoverIndex?: number | null;
  onHoverChange?: (i: number | null) => void;
}

export default function LineChart<T>({
  data,
  x,
  y,
  label,
  format,
  color = "var(--color-primary)",
  hoverIndex,
  onHoverChange,
}: LineChartProps<T>) {
  const [inner, setInner] = useState<number | null>(null);
  const hover = hoverIndex === undefined ? inner : hoverIndex;
  const setHover = onHoverChange ?? setInner;

  const { xs, ys, path, grids } = useMemo(() => {
    const xExtent = extent(data, x) as [number, number];
    let [yMin, yMax] = extent(data, y) as [number, number];
    if (yMin === yMax) {
      yMin -= 1e-6;
      yMax += 1e-6;
    }
    const pad = (yMax - yMin) * 0.08;
    yMin -= pad;
    yMax += pad;
    const xs = scaleLinear().domain(xExtent).range([LINE_PAD.left, W - LINE_PAD.right]);
    const ys = scaleLinear().domain([yMin, yMax]).range([H - LINE_PAD.bottom, LINE_PAD.top]);
    const path =
      shapeLine<T>()
        .x((d) => xs(x(d)))
        .y((d) => ys(y(d)))(data) ?? "";
    return { xs, ys, path, grids: [yMin + pad, (yMin + yMax) / 2, yMax - pad] };
  }, [data, x, y]);

  const bisect = useMemo(() => bisector<T, number>(x).center, [x]);
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W;
    setHover(bisect(data, xs.invert(px)));
  };

  const hovered = hover != null ? data[hover] : null;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
      {/* 标题 + 悬停值(文本用文本 token,不吃序列色) */}
      <text x={4} y={10} className="fill-muted-foreground" fontSize={10}>
        {hovered ? `${label} ${format(y(hovered))} @ ${x(hovered)}` : label}
      </text>
      {grids.map((v, i) => (
        <g key={i}>
          <line
            x1={LINE_PAD.left}
            x2={W - LINE_PAD.right}
            y1={ys(v)}
            y2={ys(v)}
            stroke="var(--color-border)"
            strokeWidth={0.5}
          />
          <text
            x={LINE_PAD.left - 4}
            y={ys(v) + 3}
            textAnchor="end"
            fontSize={9}
            className="fill-muted-foreground"
          >
            {format(v)}
          </text>
        </g>
      ))}
      <path d={path} fill="none" stroke={color} strokeWidth={2} vectorEffect="non-scaling-stroke" />
      {hovered && (
        <g>
          <line
            x1={xs(x(hovered))}
            x2={xs(x(hovered))}
            y1={LINE_PAD.top}
            y2={H - LINE_PAD.bottom}
            stroke="var(--color-muted-foreground)"
            strokeWidth={0.5}
            strokeDasharray="2 2"
          />
          <circle cx={xs(x(hovered))} cy={ys(y(hovered))} r={3} fill={color} />
        </g>
      )}
    </svg>
  );
}
