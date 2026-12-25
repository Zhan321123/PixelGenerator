import { listItems } from "@/api/datasets";
import Dialog from "@/components/common/Dialog";
import ImageGridView from "@/components/common/ImageGridView";
import { Button } from "@/components/ui/button";
import { useDatasetsStore } from "@/stores/datasets";
import { useCallback, useState } from "react";

/** 图片集网格:普通集可改名/删索引;留存集仅未引用图可单张真删除;预置集只读 */
export default function ImageGrid() {
  const { currentId, currentSet, refreshKey, rename, removeItem, deleteImage } =
    useDatasetsStore();
  const kind = currentSet()?.kind;
  const editable = kind === "normal";
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const fetchPage = useCallback(
    (offset: number, limit: number, q: string) => listItems(currentId!, offset, limit, q),
    [currentId]
  );

  const closeDelete = () => {
    setPendingDelete(null);
    setDeleteError(null);
  };

  const confirmDelete = async () => {
    if (!pendingDelete || deleting) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteImage(pendingDelete);
      closeDelete();
    } catch (e) {
      setDeleteError(
        (e as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
          "删除失败"
      );
    } finally {
      setDeleting(false);
    }
  };

  if (currentId == null) return null;
  return (
    <>
      <ImageGridView
        refreshKey={refreshKey}
        fetchPage={fetchPage}
        editable={editable}
        onRename={editable ? (ref, name) => rename(ref, name) : undefined}
        onRemove={
          editable
            ? (ref) => removeItem(ref)
            : kind === "all"
              ? (ref) => setPendingDelete(ref)
              : undefined
        }
        removeHint={kind === "all" ? "删除(连文件删除)" : "删除(仅删索引)"}
        emptyHint="暂无图片,点击右上角「导入图片」或拖拽文件夹到此处"
      />
      {pendingDelete && (
        <Dialog
          title="删除图片"
          desc="该图片未被任何图片集/训练集引用,删除后文件将从磁盘移除,不可恢复。"
          closeOnOverlay
          onClose={closeDelete}
        >
          {deleteError && <div className="text-xs text-destructive">{deleteError}</div>}
          <div className="mt-2 flex justify-end gap-2">
            <Button variant="outline" onClick={closeDelete}>
              取消
            </Button>
            <Button variant="destructive" disabled={deleting} onClick={confirmDelete}>
              删除
            </Button>
          </div>
        </Dialog>
      )}
    </>
  );
}
