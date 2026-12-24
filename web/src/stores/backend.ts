import { getHealth } from "@/api/health";
import { create } from "zustand";

export type BackendStatus = "connecting" | "online" | "offline";

interface BackendState {
  status: BackendStatus;
  check: () => Promise<void>;
}

export const useBackendStore = create<BackendState>((set) => ({
  status: "connecting",
  check: async () => {
    try {
      await getHealth();
      set({ status: "online" });
    } catch {
      set({ status: "offline" });
    }
  },
}));
