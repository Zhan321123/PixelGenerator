import { api } from "./client";
import type { ImageItem } from "./datasets";

export interface TrainingSetInfo {
  id: number;
  name: string;
  locked: boolean;
  tokenizer_id: number | null;
  count: number;
  model_count: number;
}

export interface TokenizerSummary {
  id: number;
  vocab_size: number;
  max_seq_len: number;
  min_frequency: number;
  created_at: string;
}

export interface TrainingSetDetail {
  id: number;
  name: string;
  locked: boolean;
  tokenizer_id: number | null;
  created_at: string;
  count: number;
  source_sets: string[];
  model_count: number;
  ckpt_count: number;
  tokenizer: TokenizerSummary | null;
}

export interface SetGeneration {
  id: number;
  prompt: string;
  created_at: string;
  step: number;
  model_name: string;
}

export interface TokenizerStats {
  vocab_size: number;
  max_seq_len: number;
  min_frequency: number;
  caption_count: number;
  empty_captions: number;
  truncated: number;
  truncation_rate: number;
  length_histogram: Record<string, number>;
  top_tokens: [string, number][];
  unused_tokens: number;
}

export interface TokenizerInfo {
  id: number;
  training_set_id: number;
  vocab_size: number;
  max_seq_len: number;
  min_frequency: number;
  created_at: string;
  stats: TokenizerStats;
}

export interface TokenizerListItem {
  id: number;
  training_set_id: number;
  training_set_name: string;
  vocab_size: number;
  max_seq_len: number;
  min_frequency: number;
  created_at: string;
}

export interface TrainTokenizerParams {
  vocab_size: number;
  max_seq_len: number;
  min_frequency: number;
}

export const listTrainingSets = () =>
  api.get<TrainingSetInfo[]>("/training-sets").then((r) => r.data);

export const createTrainingSet = (name: string, imageSetIds: number[]) =>
  api
    .post<TrainingSetInfo>("/training-sets", { name, image_set_ids: imageSetIds })
    .then((r) => r.data);

export const getTrainingSet = (id: number) =>
  api.get<TrainingSetDetail>(`/training-sets/${id}`).then((r) => r.data);

export const deleteTrainingSet = (id: number) => api.delete(`/training-sets/${id}`);

export const copyTrainingSet = (id: number, name: string) =>
  api.post<TrainingSetInfo>(`/training-sets/${id}/copy`, { name }).then((r) => r.data);

export const mergeImageSets = (id: number, imageSetIds: number[]) =>
  api
    .post<{ added: number; skipped: number }>(`/training-sets/${id}/merge`, {
      image_set_ids: imageSetIds,
    })
    .then((r) => r.data);

export const listTrainingItems = (id: number, offset = 0, limit = 50) =>
  api
    .get<{ total: number; items: ImageItem[] }>(`/training-sets/${id}/items`, {
      params: { offset, limit },
    })
    .then((r) => r.data);

export const sampleTrainingItems = (id: number, n = 10) =>
  api
    .get<ImageItem[]>(`/training-sets/${id}/items/sample`, { params: { n } })
    .then((r) => r.data);

export const listSetGenerations = (id: number, limit = 12) =>
  api
    .get<SetGeneration[]>(`/training-sets/${id}/generations`, { params: { limit } })
    .then((r) => r.data);

export const renameTrainingItem = (id: number, ref: string, name: string) =>
  api.patch(`/training-sets/${id}/items/${encodeURIComponent(ref)}`, { name });

export const removeTrainingItem = (id: number, ref: string) =>
  api.delete(`/training-sets/${id}/items/${encodeURIComponent(ref)}`);

export const trainTokenizer = (id: number, params: TrainTokenizerParams) =>
  api.post<{ task_id: string }>(`/training-sets/${id}/tokenizer/train`, params).then((r) => r.data);

export const retrainTokenizer = (id: number, params: TrainTokenizerParams) =>
  api.post<{ task_id: string }>(`/training-sets/${id}/tokenizer/retrain`, params).then((r) => r.data);

export const adoptTokenizer = (id: number, tokenizerId: number) =>
  api.post(`/training-sets/${id}/tokenizer/adopt`, { tokenizer_id: tokenizerId });

export const listTokenizers = () =>
  api.get<TokenizerListItem[]>("/tokenizers").then((r) => r.data);

export const getTokenizer = (id: number) =>
  api.get<TokenizerInfo>(`/tokenizers/${id}`).then((r) => r.data);

export const encodeText = (id: number, text: string) =>
  api.post<{ ids: number[]; tokens: string[] }>(`/tokenizers/${id}/encode`, { text }).then((r) => r.data);
