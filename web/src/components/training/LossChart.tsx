import { useState } from "react";
import type { MetricPoint } from "@/api/models";

// 两条小型多图(共享 x=step,各自 y 尺度,不做双轴);单序列无图例,标题即标注
const W = 560;
const H = 64;
const PL = 46;
const PR = 6;
const PT = 14; // 顶部留标题行
const PB = 14;

interface SeriesSpec {
  label: string;
  color: string;
  pick: (m: MetricPoint) => number;
  format: (v: number) => string;
}

const SERIES: SeriesSpec[] = [
  { label: "loss", color: "var(--color-primary)", pick: (m) => m.loss, format: (v) => v.toFixed(4) },
  { label: "lr", color: "var(--color-muted-foreground)", pick: (m) => m.lr, format: (v) => v.toExponential(1) },
];

function MiniChart({
  spec,
  metrics,
  xMin,
  xMax,
  hover,
  onHover,
}: {
  spec: SeriesSpec;
  metrics: MetricPoint[];
  xMin: number;
  xMax: number;
  hover: number | null;
  onHover: (i: number | null) => void;
}) {
  const vals = metrics.map(spec.pick);
  let yMin = Math.min(...vals);
  let yMax = Math.max(...vals);
  if (yMin === yMax) {
    yMin -= 1e-6;
    yMax += 1e-6;
  }
  const pad = (yMax - yMin) * 0.08;
  yMin -= pad;
  yMax += pad;

  const fx = (step: number) => PL + ((step - xMin) / Math.max(1, xMax - xMin)) * (W - PL - PR);
  const fy = (v: number) => PT + (1 - (v - yMin) / (yMax - yMin)) * (H - PT - PB);
  const path = metrics
    .map((m, i) => `${i === 0 ? "M" : "L"}${fx(m.step).toFixed(1)},${fy(spec.pick(m)).toFixed(1)}`)
    .join(" ");

  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W;
    const step = xMin + ((px - PL) / (W - PL - PR)) * Math.max(1, xMax - xMin);
    let best = 0;
    let bestD = Infinity;
    metrics.forEach((m, i) => {
      const d = Math.abs(m.step - step);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    });
    onHover(best);
  };

  const hovered = hover != null ? metrics[hover] : null;

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className="w-full"
      onMouseMove={onMove}
      onMouseLeave={() => onHover(null)}
    >
      {/* 标题 + 悬停值(文本用文本 token,不吃序列色) */}
      <text x={4} y={10} className="fill-muted-foreground" fontSize={10}>
        {hovered ? `${spec.label} ${spec.format(spec.pick(hovered))} @ step ${hovered.step}` : spec.label}
      </text>
      {/* 暗淡网格:min/mid/max 三线 */}
      {[yMin + pad, (yMin + yMax) / 2, yMax - pad].map((v, i) => (
        <g key={i}>
          <line x1={PL} x2={W - PR} y1={fy(v)} y2={fy(v)} stroke="var(--color-border)" strokeWidth={0.5} />
          <text x={PL - 4} y={fy(v) + 3} textAnchor="end" fontSize={9} className="fill-muted-foreground">
            {spec.format(v)}
          </text>
        </g>
      ))}
      <path d={path} fill="none" stroke={spec.color} strokeWidth={2} vectorEffect="non-scaling-stroke" />
      {hovered && (
        <g>
          <line
            x1={fx(hovered.step)}
            x2={fx(hovered.step)}
            y1={PT}
            y2={H - PB}
            stroke="var(--color-muted-foreground)"
            strokeWidth={0.5}
            strokeDasharray="2 2"
          />
          <circle cx={fx(hovered.step)} cy={fy(spec.pick(hovered))} r={3} fill={spec.color} />
        </g>
      )}
    </svg>
  );
}

/** loss / lr 训练曲线(数据落库,重开页面仍在);悬停十字线双图联动 */
export default function LossChart({ metrics }: { metrics: MetricPoint[] }) {
  const [hover, setHover] = useState<number | null>(null);
  if (metrics.length < 2) {
    return (
      <div className="flex h-16 items-center justify-center rounded-md border border-dashed text-xs text-muted-foreground">
        训练开始后显示 loss / lr 曲线
      </div>
    );
  }
  const xMin = metrics[0].step;
  const xMax = metrics[metrics.length - 1].step;
  return (
    <div className="flex flex-col">
      {SERIES.map((s) => (
        <MiniChart
          key={s.label}
          spec={s}
          metrics={metrics}
          xMin={xMin}
          xMax={xMax}
          hover={hover}
          onHover={setHover}
        />
      ))}
      <div className="flex justify-between text-[10px] text-muted-foreground" style={{ paddingLeft: PL, paddingRight: PR }}>
        <span>step {xMin}</span>
        <span>step {xMax}</span>
      </div>
    </div>
  );
}
