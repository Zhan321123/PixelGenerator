import * as ds from "@/api/datasets";
import type { ImageItem, ImageSetInfo } from "@/api/datasets";
import { create } from "zustand";

interface DatasetsState {
  sets: ImageSetInfo[];
  currentId: number | null;
  items: ImageItem[];
  total: number;
  currentSet: () => ImageSetInfo | undefined;
  loadSets: () => Promise<void>;
  select: (id: number) => Promise<void>;
  reloadItems: () => Promise<void>;
  create: (name: string) => Promise<void>;
  removeSet: (id: number) => Promise<void>;
  rename: (ref: string, name: string) => Promise<void>;
  removeItem: (ref: string) => Promise<void>;
}

export const useDatasetsStore = create<DatasetsState>((set, get) => ({
  sets: [],
  currentId: null,
  items: [],
  total: 0,

  currentSet: () => get().sets.find((s) => s.id === get().currentId),

  loadSets: async () => {
    const sets = await ds.listSets();
    const currentId = get().currentId;
    const stillThere = sets.some((s) => s.id === currentId);
    // 默认选中「所有图片」集
    const fallback = sets.find((s) => s.kind === "all")?.id ?? sets[0]?.id ?? null;
    set({ sets, currentId: stillThere ? currentId : fallback });
    await get().reloadItems();
  },

  select: async (id) => {
    set({ currentId: id });
    await get().reloadItems();
  },

  reloadItems: async () => {
    const { currentId } = get();
    if (currentId == null) {
      set({ items: [], total: 0 });
      return;
    }
    const { total, items } = await ds.listItems(currentId, 0, 50);
    set({ items, total });
  },

  create: async (name) => {
    const created = await ds.createSet(name);
    await get().loadSets();
    await get().select(created.id);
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
    set((s) => ({
      items: s.items.map((i) => (i.ref === ref ? { ...i, name } : i)),
    }));
  },

  removeItem: async (ref) => {
    const { currentId } = get();
    if (currentId == null) return;
    await ds.removeItem(currentId, ref);
    set((s) => ({
      items: s.items.filter((i) => i.ref !== ref),
      total: s.total - 1,
      sets: s.sets.map((x) => (x.id === currentId ? { ...x, count: x.count - 1 } : x)),
    }));
  },
}));
