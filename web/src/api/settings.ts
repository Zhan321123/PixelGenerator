import { api } from "./client";

export interface AppSettings {
  train_prompts: string[]; // 断点探针样图提示词(≤25,正方形网格)
  gen_prompts: string[];   // 出图页预填提示词
}

export const getSettings = () =>
  api.get<AppSettings>("/settings").then((r) => r.data);

export const saveSettings = (s: AppSettings) =>
  api.put<AppSettings>("/settings", s).then((r) => r.data);
