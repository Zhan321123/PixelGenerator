import { gcImages, importBatch } from "@/api/datasets";
import Dialog, { ConfirmDialog } from "@/components/common/Dialog";
import CleanDialog from "@/components/datasets/CleanDialog";
import ImageGrid from "@/components/datasets/ImageGrid";
import PruneSizeDialog from "@/components/datasets/PruneSizeDialog";
import SetList from "@/components/datasets/SetList";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useTaskDone } from "@/hooks/useTaskDone";
import { useDatasetsStore } from "@/stores/datasets";
import { Eraser, FolderInput, Loader2, Recycle, Ruler } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

const BATCH_SIZE = 200;

/** 递归遍历拖拽条目(文件夹),仅收 png */
async function collectDroppedPngs(items: DataTransferItemList): Promise<File[]> {
  const out: File[] = [];
  const walk = (entry: FileSystemEntry): Promise<void> =>
    new Promise((resolve) => {
      if (entry.isFile) {
        (entry as FileSystemFileEntry).file(
          (f) => {
            if (f.name.toLowerCase().endsWith(".png")) out.push(f);
            resolve();
          },
          () => resolve()
        );
      } else if (entry.isDirectory) {
        // readEntries 一次最多吐 100 条,必须循环读到空
        const reader = (entry as FileSystemDirectoryEntry).createReader();
        const readBatch = (): void =>
          reader.readEntries(
            (ents) => {
              if (ents.length === 0) return resolve();
              Promise.all(ents.map(walk)).then(() => readBatch());
            },
            () => resolve()
          );
        readBatch();
      } else {
        resolve();
      }
    });
  await Promise.all(
    Array.from(items)
      .map((i) => i.webkitGetAsEntry())
      .filter((e): e is FileSystemEntry => e !== null)
      .map(walk)
  );
  return out;
}

interface ImportProgress {
  done: number;
  total: number;
  added: number;
  duplicated: number;
}

export default function DatasetsPage() {
  const { sets, currentId, currentSet, loadSets, refresh } = useDatasetsStore();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [cleanOpen, setCleanOpen] = useState(false);
  const [pruneOpen, setPruneOpen] = useState(false);
  const [gcOpen, setGcOpen] = useState(false);
  const [failedList, setFailedList] = useState<string[] | null>(null);
  const [dragging, setDragging] = useState(false);
  const [importing, setImporting] = useState<ImportProgress | null>(null);
  const dragDepth = useRef(0);

  useEffect(() => {
    loadSets();
  }, [loadSets]);

  const importable = currentSet()?.kind === "normal";

  const importFiles = useCallback(
    async (files: File[]) => {
      if (currentId == null || files.length === 0) return;
      const failed: string[] = [];
      let added = 0;
      let duplicated = 0;
      setImporting({ done: 0, total: files.length, added, duplicated });
      try {
        for (let i = 0; i < files.length; i += BATCH_SIZE) {
          const r = await importBatch(currentId, files.slice(i, i + BATCH_SIZE));
          added += r.added;
          duplicated += r.duplicated;
          failed.push(...r.failed);
          setImporting({
            done: Math.min(i + BATCH_SIZE, files.length),
            total: files.length,
            added,
            duplicated,
          });
        }
      } finally {
        setImporting(null);
        await loadSets();
        refresh();
        if (failed.length > 0) setFailedList(failed);
      }
    },
    [currentId, loadSets, refresh]
  );

  const onDrop = useCallback(
    async (e: React.DragEvent) => {
      e.preventDefault();
      dragDepth.current = 0;
      setDragging(false);
      if (!importable || importing) return;
      const files = await collectDroppedPngs(e.dataTransfer.items);
      if (files.length > 0) await importFiles(files);
    },
    [importable, importing, importFiles]
  );

  const onTaskDone = useCallback(
    () => {
      loadSets();
      refresh();
    },
    [loadSets, refresh]
  );
  useTaskDone((t) => {
    if ((t.kind === "clean" || t.kind === "gc") && t.status === "done") onTaskDone();
  });

  return (
    <div className="flex h-full gap-4">
      <SetList />
      <div
        className="relative flex min-w-0 flex-1 flex-col gap-3"
        onDragOver={(e) => e.preventDefault()}
        onDragEnter={(e) => {
          e.preventDefault();
          dragDepth.current += 1;
          if (importable) setDragging(true);
        }}
        onDragLeave={() => {
          dragDepth.current -= 1;
          if (dragDepth.current <= 0) setDragging(false);
        }}
        onDrop={onDrop}
      >
        <div className="flex h-9 shrink-0 items-center justify-between gap-2">
          <div className="flex min-w-0 items-baseline gap-2">
            <h2 className="truncate text-lg font-semibold">{currentSet()?.name ?? "…"}</h2>
            <span className="shrink-0 text-sm text-muted-foreground">
              {currentSet()?.kind === "all" ? "留存集,可清理/单删未引用图" : ""}
            </span>
          </div>
          <div className="flex shrink-0 gap-2">
            {importable && (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={importing !== null}
                  onClick={() => fileInputRef.current?.click()}
                >
                  {importing ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <FolderInput className="size-4" />
                  )}
                  导入图片
                </Button>
                <Button variant="outline" size="sm" onClick={() => setCleanOpen(true)}>
                  <Eraser className="size-4" />
                  自动清洗
                </Button>
                <Button variant="outline" size="sm" onClick={() => setPruneOpen(true)}>
                  <Ruler className="size-4" />
                  删除非特定尺寸
                </Button>
              </>
            )}
            {currentSet()?.kind === "all" && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setGcOpen(true)}
              >
                <Recycle className="size-4" />
                清理未引用
              </Button>
            )}
          </div>
        </div>

        {importing && (
          <div className="shrink-0 text-xs text-muted-foreground">
            导入中 {importing.done}/{importing.total} · 新增 {importing.added} · 重复{" "}
            {importing.duplicated}
          </div>
        )}

        <div className="min-h-0 flex-1">
          <ImageGrid />
        </div>

        {dragging && (
          <div
            className={cn(
              "pointer-events-none absolute inset-0 z-10 flex items-center justify-center",
              "rounded-lg border-2 border-dashed border-primary bg-background/80 text-lg"
            )}
          >
            松开以导入 PNG(递归读取文件夹)
          </div>
        )}
      </div>

      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="hidden"
        // 选择整个文件夹;非标准属性,TS 无定义故绕过
        {...({ webkitdirectory: "" } as object)}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []).filter((f) =>
            f.name.toLowerCase().endsWith(".png")
          );
          e.target.value = "";
          if (files.length > 0) importFiles(files);
        }}
      />

      {cleanOpen && currentId != null && (
        <CleanDialog setId={currentId} onClose={() => setCleanOpen(false)} />
      )}
      {pruneOpen && currentId != null && (
        <PruneSizeDialog
          setId={currentId}
          onClose={() => setPruneOpen(false)}
          onPruned={() => {
            loadSets();
            refresh();
          }}
        />
      )}
      {gcOpen && (
        <ConfirmDialog
          title="清理未引用图片"
          desc="清理未被任何图片集/训练集引用的图片?文件将被删除。"
          confirmText="清理"
          onConfirm={async () => {
            await gcImages();
          }}
          onClose={() => setGcOpen(false)}
        />
      )}
      {failedList && (
        <Dialog
          title="部分图片无法解码"
          desc={`${failedList.length} 张已跳过`}
          closeOnOverlay
          onClose={() => setFailedList(null)}
        >
          <div className="max-h-40 overflow-auto rounded-md border px-2 py-1.5 text-xs text-muted-foreground">
            {failedList.slice(0, 10).map((f, i) => (
              <div key={i} className="truncate">
                {f}
              </div>
            ))}
            {failedList.length > 10 && <div>…共 {failedList.length} 张</div>}
          </div>
          <div className="mt-2 flex justify-end">
            <Button variant="outline" onClick={() => setFailedList(null)}>
              知道了
            </Button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
