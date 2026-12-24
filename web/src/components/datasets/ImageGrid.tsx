import ImageGridView from "@/components/common/ImageGridView";
import { useDatasetsStore } from "@/stores/datasets";

/** 图片集网格:普通集可编辑,留存集/预置集只读 */
export default function ImageGrid() {
  const { items, total, currentSet, rename, removeItem } = useDatasetsStore();
  const editable = currentSet()?.kind === "normal";
  return (
    <ImageGridView
      items={items}
      total={total}
      editable={editable}
      onRename={(ref, name) => rename(ref, name)}
      onRemove={(ref) => removeItem(ref)}
      emptyHint="暂无图片,点击右上角「导入图片」或拖拽文件夹到此处"
    />
  );
}
