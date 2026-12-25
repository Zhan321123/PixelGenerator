import { listTrainingItems } from "@/api/training";
import ImageGridView from "@/components/common/ImageGridView";
import { useTrainingStore } from "@/stores/training";
import { useCallback, type ReactNode } from "react";

/** 训练集图片网格:锁定前可改标注(caption)/删除;总数由页头展示,搜索行不重复 */
export default function ItemsPanel({ actions }: { actions?: ReactNode }) {
  const { detail, refreshKey, rename, removeItem } = useTrainingStore();
  const editable = !!detail && !detail.locked;
  const id = detail?.id;
  const fetchPage = useCallback(
    (offset: number, limit: number, q: string) => listTrainingItems(id!, offset, limit, q),
    [id]
  );
  if (id == null) return null;
  return (
    <ImageGridView
      refreshKey={refreshKey}
      fetchPage={fetchPage}
      editable={editable}
      onRename={(ref, name) => rename(ref, name)}
      onRemove={editable ? (ref) => removeItem(ref) : undefined}
      emptyHint="训练集为空,点击「追加图片集」选图"
      actions={actions}
      hideTotal
    />
  );
}
