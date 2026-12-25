import * as ds from "@/api/datasets";
import type { ImageSetInfo } from "@/api/datasets";
import { create } from "zustand";

interface DatasetsState {
  sets: ImageSetInfo[];
  currentId: number | null;
  /** 内容版本号:条目增删改/导入/清洗后自增,网格据此重取 */
  refreshKey: number;
  currentSet: () => ImageSetInfo | undefined;
  loadSets: () => Promise<void>;
  select: (id: number) => void;
  refresh: () => void;
  create: (name: string) => Promise<void>;
  removeSet: (id: number) => Promise<void>;
  rename: (ref: string, name: string) => Promise<void>;
  removeItem: (ref: string) => Promise<void>;
  /** 留存集单张真删除(未被引用才成功) */
  deleteImage: (ref: string) => Promise<void>;
}

export const useDatasetsStore = create<DatasetsState>((set, get) => ({
  sets: [],
  currentId: null,
  refreshKey: 0,

  currentSet: () => get().sets.find((s) => s.id === get().currentId),

  loadSets: async () => {
    const sets = await ds.listSets();
    const currentId = get().currentId;
    const stillThere = sets.some((s) => s.id === currentId);
    // 默认选中「所有图片」集
    const fallback = sets.find((s) => s.kind === "all")?.id ?? sets[0]?.id ?? null;
    set({ sets, currentId: stillThere ? currentId : fallback });
  },

  select: (id) => set({ currentId: id }),

  refresh: () => set((s) => ({ refreshKey: s.refreshKey + 1 })),

  create: async (name) => {
    const created = await ds.createSet(name);
    await get().loadSets();
    get().select(created.id);
  },

  removeSet: async (id) => {
    await ds.deleteSet(id);
    set({ currentId: null });
    await get().loadSets();
  },

  rename: async (ref, name) => {
    const { currentId } = get();
    if (currentId == null) return;
    await ds.renameItem(currentId, ref, name);
    get().refresh();
  },

  removeItem: async (ref) => {
    const { currentId } = get();
    if (currentId == null) return;
    await ds.removeItem(currentId, ref);
    set((s) => ({
      sets: s.sets.map((x) => (x.id === currentId ? { ...x, count: x.count - 1 } : x)),
    }));
    get().refresh();
  },

  deleteImage: async (ref) => {
    await ds.deleteImage(ref);
    const { currentId } = get();
    set((s) => ({
      sets: s.sets.map((x) => (x.id === currentId ? { ...x, count: x.count - 1 } : x)),
    }));
    get().refresh();
  },
}));
