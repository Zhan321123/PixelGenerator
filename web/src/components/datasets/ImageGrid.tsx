import { listItems } from "@/api/datasets";
import ImageGridView from "@/components/common/ImageGridView";
import { useDatasetsStore } from "@/stores/datasets";
import { useCallback } from "react";

/** 图片集网格:普通集可编辑,留存集/预置集只读 */
export default function ImageGrid() {
  const { currentId, currentSet, refreshKey, rename, removeItem } = useDatasetsStore();
  const editable = currentSet()?.kind === "normal";
  const fetchPage = useCallback(
    (offset: number, limit: number, q: string) => listItems(currentId!, offset, limit, q),
    [currentId]
  );
  if (currentId == null) return null;
  return (
    <ImageGridView
      refreshKey={refreshKey}
      fetchPage={fetchPage}
      editable={editable}
      onRename={(ref, name) => rename(ref, name)}
      onRemove={(ref) => removeItem(ref)}
      emptyHint="暂无图片,点击右上角「导入图片」或拖拽文件夹到此处"
    />
  );
}
