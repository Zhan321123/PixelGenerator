import { getSettings } from "@/api/settings";
import type { BgFill } from "@/lib/bg-fill";
import { create } from "zustand";

/** 全局设置中需要随处消费的展示项;离线/未加载时保持默认 */
interface SettingsState {
  bgFill: BgFill;
  load: () => Promise<void>;
  setBgFill: (f: BgFill) => void;
}

export const useSettingsStore = create<SettingsState>((set) => ({
  bgFill: "grid8",
  load: async () => {
    try {
      const s = await getSettings();
      set({ bgFill: s.bg_fill });
    } catch {
      /* 离线保持默认 */
    }
  },
  setBgFill: (bgFill) => set({ bgFill }),
}));
