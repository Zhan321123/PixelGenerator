import { useEffect, useRef } from "react";

import type { TaskInfo } from "@/api/datasets";
import { useTasksStore } from "@/stores/tasks";

/** 任务从运行中转出(done/error)时回调一次;用于页面刷新数据 */
export function useTaskDone(onDone: (t: TaskInfo) => void) {
  const tasks = useTasksStore((s) => s.tasks);
  const seen = useRef<Set<string>>(new Set());

  useEffect(() => {
    for (const t of tasks) {
      if (t.status !== "running" && !seen.current.has(t.id)) {
        seen.current.add(t.id);
        onDone(t);
      }
    }
  }, [tasks, onDone]);
}
