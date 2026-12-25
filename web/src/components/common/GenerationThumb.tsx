import { generationUrl } from "@/api/generate";
import { bgFillStyle } from "@/lib/bg-fill";
import { useSettingsStore } from "@/stores/settings";
import { X } from "lucide-react";

/** 生成图缩略块:出图结果与训练概览「最近生成图」共用,尺寸一致(h-24 w-24);
 *  悬停底部显示提示词,传 onDelete 时右上角出删除按钮 */
export default function GenerationThumb({
  id,
  prompt,
  title,
  onDelete,
}: {
  id: number;
  prompt: string;
  title?: string;
  onDelete?: (id: number) => void | Promise<void>;
}) {
  const bgFill = useSettingsStore((s) => s.bgFill);
  return (
    <div className="group relative">
      <img
        src={generationUrl(id)}
        alt={prompt}
        title={title ?? prompt}
        loading="lazy"
        className="h-24 w-24 rounded-md border"
        style={{ ...bgFillStyle(bgFill), imageRendering: "pixelated" }}
      />
      <div className="absolute inset-x-0 bottom-0 truncate rounded-b-md bg-black/60 px-1 text-[10px] text-white opacity-0 group-hover:opacity-100">
        {prompt}
      </div>
      {onDelete && (
        <button
          className="absolute right-0.5 top-0.5 hidden rounded bg-black/60 p-0.5 text-white group-hover:block"
          title="删除"
          onClick={() => void onDelete(id)}
        >
          <X className="size-3" />
        </button>
      )}
    </div>
  );
}
