import { api } from "./client";

export interface ImageSetInfo {
  id: number;
  name: string;
  kind: "all" | "normal" | "preset";
  count: number;
}

export interface ImageItem {
  ref: string;
  name: string;
  width: number;
  height: number;
  mode: string;
  /** 仅留存集条目返回:除本集外是否仍被引用(未被引用才可真删除) */
  referenced?: boolean;
}

export interface TaskInfo {
  id: string;
  kind: string;
  label: string;
  lane: string;
  status: "running" | "done" | "error" | "canceled";
  progress: number;
  total: number;
  message: string;
  meta: Record<string, number | string>;
  result: Record<string, unknown> | null;
  error: string | null;
}

export interface ImportResult {
  added: number;
  duplicated: number;
  failed: string[];
}

export const listSets = () => api.get<ImageSetInfo[]>("/image-sets").then((r) => r.data);

export const createSet = (name: string) =>
  api.post<ImageSetInfo>("/image-sets", { name }).then((r) => r.data);

export const deleteSet = (id: number) => api.delete(`/image-sets/${id}`);

export const listItems = (setId: number, offset = 0, limit = 50, q = "") =>
  api
    .get<{ total: number; items: ImageItem[] }>(`/image-sets/${setId}/items`, {
      params: { offset, limit, q },
    })
    .then((r) => r.data);

export const importBatch = (setId: number, files: File[]) => {
  const form = new FormData();
  files.forEach((f) => form.append("files", f, f.name));
  return api
    .post<ImportResult>(`/image-sets/${setId}/import`, form, { timeout: 300_000 })
    .then((r) => r.data);
};

export const renameItem = (setId: number, ref: string, name: string) =>
  api.patch(`/image-sets/${setId}/items/${encodeURIComponent(ref)}`, { name });

export const removeItem = (setId: number, ref: string) =>
  api.delete(`/image-sets/${setId}/items/${encodeURIComponent(ref)}`);

export const cleanSet = (setId: number, rules: string[]) =>
  api
    .post<{ task_id: string }>(`/image-sets/${setId}/clean`, { rules })
    .then((r) => r.data);

export const pruneSize = (setId: number, size: number) =>
  api
    .post<{ removed: number }>(`/image-sets/${setId}/prune-size`, { size })
    .then((r) => r.data);

/** 留存集单删:未被引用才成功,被引用 409(连文件真删除) */
export const deleteImage = (ref: string) =>
  api.delete(`/images/${encodeURIComponent(ref)}`);

export const gcImages = () => api.post<{ task_id: string }>("/image-sets/gc").then((r) => r.data);

export const cancelTask = (taskId: string) => api.post(`/tasks/${taskId}/cancel`);

export const imageUrl = (ref: string) => `/api/images/${encodeURIComponent(ref)}`;
