import * as ts from "@/api/training";
import type { TrainingSetDetail, TrainingSetInfo } from "@/api/training";
import { create } from "zustand";

interface TrainingState {
  sets: TrainingSetInfo[];
  currentId: number | null;
  detail: TrainingSetDetail | null;
  /** 内容版本号:条目增删改/合并后自增,网格据此重取 */
  refreshKey: number;
  loadSets: () => Promise<void>;
  select: (id: number) => Promise<void>;
  reloadDetail: () => Promise<void>;
  refresh: () => void;
  create: (name: string, imageSetIds: number[]) => Promise<void>;
  copy: (name: string) => Promise<void>;
  removeSet: () => Promise<void>;
  merge: (imageSetIds: number[]) => Promise<void>;
  rename: (ref: string, name: string) => Promise<void>;
  removeItem: (ref: string) => Promise<void>;
}

export const useTrainingStore = create<TrainingState>((set, get) => ({
  sets: [],
  currentId: null,
  detail: null,
  refreshKey: 0,

  loadSets: async () => {
    const sets = await ts.listTrainingSets();
    const currentId = get().currentId;
    const valid = sets.some((s) => s.id === currentId) ? currentId : (sets[0]?.id ?? null);
    set({ sets, currentId: valid });
    if (valid != null) await get().select(valid);
    else set({ detail: null });
  },

  select: async (id) => {
    set({ currentId: id });
    await get().reloadDetail();
  },

  reloadDetail: async () => {
    const { currentId } = get();
    if (currentId == null) return;
    set({ detail: await ts.getTrainingSet(currentId) });
  },

  refresh: () => set((s) => ({ refreshKey: s.refreshKey + 1 })),

  create: async (name, imageSetIds) => {
    const created = await ts.createTrainingSet(name, imageSetIds);
    await get().loadSets();
    await get().select(created.id);
  },

  copy: async (name) => {
    const { currentId } = get();
    if (currentId == null) return;
    const copied = await ts.copyTrainingSet(currentId, name);
    await get().loadSets();
    await get().select(copied.id);
  },

  removeSet: async () => {
    const { currentId } = get();
    if (currentId == null) return;
    await ts.deleteTrainingSet(currentId);
    set({ currentId: null });
    await get().loadSets();
  },

  merge: async (imageSetIds) => {
    const { currentId } = get();
    if (currentId == null) return;
    await ts.mergeImageSets(currentId, imageSetIds);
    await Promise.all([get().reloadDetail(), get().loadSets()]);
    get().refresh();
  },

  rename: async (ref, name) => {
    const { currentId } = get();
    if (currentId == null) return;
    await ts.renameTrainingItem(currentId, ref, name);
    get().refresh();
  },

  removeItem: async (ref) => {
    const { currentId } = get();
    if (currentId == null) return;
    await ts.removeTrainingItem(currentId, ref);
    set((s) => ({
      sets: s.sets.map((x) => (x.id === currentId ? { ...x, count: x.count - 1 } : x)),
      detail: s.detail ? { ...s.detail, count: s.detail.count - 1 } : s.detail,
    }));
    get().refresh();
  },
}));
