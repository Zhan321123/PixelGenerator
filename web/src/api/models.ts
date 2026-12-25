import { api } from "./client";

export interface FixedParamsInput {
  output_size: number;
  patch_size: number;
  hidden_size: number;
  num_heads: number;
  mlp_ratio: number;
  dropout_prob: number;
  depth: number;
  text_depth: number;
}

export interface FixedParams extends FixedParamsInput {
  tokenizer_id: number;
  vocab_size: number;
  max_seq_len: number;
  pad_token_id: number;
  mean: number[];
  std: number[];
  params_count: number;
}

export type ModelStatus = "configuring" | "training" | "idle";

export interface TempParams {
  num_epochs: number;
  batch_size: number;
  num_workers: number;
  lr: number;
  optimizer: "adamw" | "muon";
  ema_decay: number;
  save_every: number;
  ckpt_id: number | null;
  adamw_lr: number | null;
}

export interface ModelInfo {
  id: number;
  training_set_id: number;
  name: string;
  status: ModelStatus;
  parent_model_id: number | null;
  created_at: string;
  ckpt_count: number;
  params_count: number | null;
  temp: Partial<TempParams> | null;
}

export interface ModelDetail {
  id: number;
  training_set_id: number;
  name: string;
  status: ModelStatus;
  parent_model_id: number | null;
  created_at: string;
  temp: Partial<TempParams> | null;
  fixed: FixedParams;
  storage_bytes: number;
}

export interface CheckpointInfo {
  id: number;
  model_id: number;
  step: number;
  path: string;
  metrics: { loss?: number };
  created_at: string;
  has_sample: boolean;
}

export interface MetricPoint {
  step: number;
  loss: number;
  lr: number;
}

export interface CompatCheckpoint {
  checkpoint_id: number;
  step: number;
  model_id: number;
  model_name: string;
  training_set_id: number;
  loss: number | null;
  own: boolean;
}

export const listModels = (setId: number) =>
  api.get<ModelInfo[]>("/models", { params: { training_set_id: setId } }).then((r) => r.data);

export const getModel = (id: number) =>
  api.get<ModelDetail>(`/models/${id}`).then((r) => r.data);

export const estimateParams = (trainingSetId: number, fixed: FixedParamsInput) =>
  api
    .post<{ params: number }>("/models/estimate", {
      training_set_id: trainingSetId,
      fixed,
    })
    .then((r) => r.data);

export const createModel = (trainingSetId: number, name: string, fixed: FixedParamsInput) =>
  api
    .post<ModelDetail>("/models", { training_set_id: trainingSetId, name, fixed })
    .then((r) => r.data);

export const deleteModel = (id: number) => api.delete(`/models/${id}`);

export const deriveModel = (id: number, checkpointId: number, targetSetId: number, name: string) =>
  api
    .post<ModelDetail>(`/models/${id}/derive`, {
      checkpoint_id: checkpointId,
      target_training_set_id: targetSetId,
      name,
    })
    .then((r) => r.data);

export const startTrain = (id: number, temp: TempParams) =>
  api.post<{ task_id: string }>(`/models/${id}/train`, temp).then((r) => r.data);

export const stopTrain = (id: number) => api.post(`/models/${id}/stop`);

export const listCheckpoints = (id: number) =>
  api.get<CheckpointInfo[]>(`/models/${id}/checkpoints`).then((r) => r.data);

export const deleteCheckpoint = (modelId: number, ckptId: number) =>
  api.delete(`/models/${modelId}/checkpoints/${ckptId}`);

export const listMetrics = (id: number) =>
  api.get<MetricPoint[]>(`/models/${id}/metrics`).then((r) => r.data);

export const compatibleCheckpoints = (id: number) =>
  api.get<CompatCheckpoint[]>(`/models/${id}/compatible-checkpoints`).then((r) => r.data);

export const sampleUrl = (modelId: number, ckptId: number) =>
  `/api/models/${modelId}/checkpoints/${ckptId}/sample`;
