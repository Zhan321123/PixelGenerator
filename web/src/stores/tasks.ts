import type { TaskInfo } from "@/api/datasets";
import { create } from "zustand";

interface TasksState {
  tasks: TaskInfo[];
  connect: () => void;
}

let ws: WebSocket | null = null;

/** 任务进度全局通道:连一次,断线自动重连 */
export const useTasksStore = create<TasksState>((set) => ({
  tasks: [],
  connect: () => {
    if (ws) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws/tasks`);
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data);
      if (msg.type === "snapshot") {
        set({ tasks: msg.tasks });
      } else if (msg.type === "task") {
        const task = msg.task as TaskInfo;
        set((s) => ({
          tasks: s.tasks.some((t) => t.id === task.id)
            ? s.tasks.map((t) => (t.id === task.id ? task : t))
            : [...s.tasks, task],
        }));
      }
    };
    ws.onclose = () => {
      ws = null;
      setTimeout(() => useTasksStore.getState().connect(), 2000);
    };
  },
}));
