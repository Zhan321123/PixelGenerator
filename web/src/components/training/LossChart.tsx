import { useState } from "react";
import type { MetricPoint } from "@/api/models";
import LineChart, { LINE_PAD } from "@/components/charts/LineChart";

// 两条小型多图(共享 x=step,各自 y 尺度,不做双轴);单序列无图例,标题即标注;纵轴均 log
const getStep = (m: MetricPoint) => m.step;
const SERIES = [
  { label: "loss", color: "var(--color-primary)", pick: (m: MetricPoint) => m.loss, format: (v: number) => v.toPrecision(3) },
  { label: "lr", color: "var(--color-muted-foreground)", pick: (m: MetricPoint) => m.lr, format: (v: number) => v.toExponential(1) },
];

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
        <LineChart
          key={s.label}
          data={metrics}
          x={getStep}
          y={s.pick}
          label={s.label}
          color={s.color}
          format={s.format}
          log
          hoverIndex={hover}
          onHoverChange={setHover}
        />
      ))}
      <div
        className="flex justify-between text-[10px] text-muted-foreground"
        style={{ paddingLeft: LINE_PAD.left, paddingRight: LINE_PAD.right }}
      >
        <span>step {xMin}</span>
        <span>step {xMax}</span>
      </div>
    </div>
  );
}
