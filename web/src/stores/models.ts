import * as api from "@/api/models";
import type { ModelInfo } from "@/api/models";
import { create } from "zustand";

/** 当前训练集下的模型列表;动作收敛在 ModelsPanel,store 只管数据与刷新 */
interface ModelsState {
  setId: number | null;
  models: ModelInfo[];
  load: (setId: number) => Promise<void>;
  reload: () => Promise<void>;
  clear: () => void;
}

export const useModelsStore = create<ModelsState>((set, get) => ({
  setId: null,
  models: [],

  load: async (setId) => {
    set({ setId, models: await api.listModels(setId) });
  },

  reload: async () => {
    const { setId } = get();
    if (setId != null) set({ models: await api.listModels(setId) });
  },

  clear: () => set({ setId: null, models: [] }),
}));
