import { max, scaleBand, scaleLinear } from "d3";

const W = 560;
const H = 64;
const MIN_BAR = (H * 4) / 100; // 极小值仍可见,对齐原先 min-height: 4%

interface HistogramProps {
  /** [桶标签, 数量],内部按桶标签升序 */
  data: ReadonlyArray<readonly [number, number]>;
  formatTip?: (bucket: number, count: number) => string;
}

/** 桶计数直方图:柱宽随容器自适应(scaleBand),tooltip 用 <title> */
export default function Histogram({ data, formatTip = (k, v) => `${k}: ${v}` }: HistogramProps) {
  if (data.length === 0) return <div className="h-16" />;
  const sorted = [...data].sort((a, b) => a[0] - b[0]);
  const xs = scaleBand()
    .domain(sorted.map(([k]) => String(k)))
    .range([0, W])
    .padding(0.15);
  const ys = scaleLinear()
    .domain([0, max(sorted, ([, v]) => v) ?? 1])
    .range([0, H]);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-16 w-full">
      {sorted.map(([k, v]) => (
        <rect
          key={k}
          x={xs(String(k))}
          y={H - Math.max(ys(v), MIN_BAR)}
          width={xs.bandwidth()}
          height={Math.max(ys(v), MIN_BAR)}
          rx={2}
          className="fill-primary/70"
        >
          <title>{formatTip(k, v)}</title>
        </rect>
      ))}
    </svg>
  );
}
