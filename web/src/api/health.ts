import { api } from "./client";

export interface HealthResp {
  status: string;
}

export async function getHealth(): Promise<HealthResp> {
  const { data } = await api.get<HealthResp>("/health");
  return data;
}
