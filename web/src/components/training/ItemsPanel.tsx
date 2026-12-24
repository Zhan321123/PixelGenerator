import ImageGridView from "@/components/common/ImageGridView";
import { useTrainingStore } from "@/stores/training";

/** 训练集图片网格:锁定前可改标注(caption)/删除 */
export default function ItemsPanel() {
  const { detail, items, total, rename, removeItem } = useTrainingStore();
  const editable = !!detail && !detail.locked;
  return (
    <ImageGridView
      items={items}
      total={total}
      editable={editable}
      onRename={(ref, name) => rename(ref, name)}
      onRemove={(ref) => removeItem(ref)}
      emptyHint="训练集为空,点击「追加图片集」选图"
    />
  );
}
