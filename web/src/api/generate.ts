import { api } from "./client";

export interface GenerationItem {
  id: number;
  prompt: string;
  path: string;
  batch: string;
  created_at: string;
  step: number;
  model_id: number;
  model_name: string;
  cfg_scale: number | null;
  steps: number | null;
}

export interface GenerateParams {
  checkpoint_id: number;
  prompts: string[];
  count_per_prompt: number;
  cfg_scale: number;
  steps: number;
}

export const startGenerate = (p: GenerateParams) =>
  api.post<{ task_id: string }>("/generate", p).then((r) => r.data);

export const listHistory = (limit = 200) =>
  api.get<GenerationItem[]>("/generate/history", { params: { limit } }).then((r) => r.data);

export const deleteGeneration = (id: number) => api.delete(`/generate/${id}`);

export const clearGenerations = () => api.delete("/generate");

export const generationUrl = (id: number) => `/api/generate/${id}/image`;
