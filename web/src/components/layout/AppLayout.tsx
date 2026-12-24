import { Badge } from "@/components/ui/badge";
import TasksBar from "@/components/layout/TasksBar";
import { cn } from "@/lib/utils";
import { useBackendStore } from "@/stores/backend";
import { useTasksStore } from "@/stores/tasks";
import { Database, FlaskConical, Loader2, Sparkles, Wifi, WifiOff } from "lucide-react";
import { useEffect } from "react";
import { NavLink, Outlet } from "react-router-dom";

const NAV = [
  { to: "/datasets", label: "数据集", icon: Database },
  { to: "/training", label: "训练", icon: FlaskConical },
  { to: "/generate", label: "出图", icon: Sparkles },
];

const STATUS_META = {
  online: { text: "后端已连接", variant: "secondary" as const, Icon: Wifi },
  offline: { text: "后端未连接", variant: "destructive" as const, Icon: WifiOff },
  connecting: { text: "连接中", variant: "outline" as const, Icon: Loader2 },
};

export default function AppLayout() {
  const { status, check } = useBackendStore();
  const connectTasks = useTasksStore((s) => s.connect);

  useEffect(() => {
    check();
    connectTasks();
    const timer = setInterval(check, 5000);
    return () => clearInterval(timer);
  }, [check, connectTasks]);

  // 全局拦截拖拽默认行为,防窗口/浏览器导航到图片(导入区自行处理 drop)
  useEffect(() => {
    const prevent = (e: DragEvent) => e.preventDefault();
    window.addEventListener("dragover", prevent);
    window.addEventListener("drop", prevent);
    return () => {
      window.removeEventListener("dragover", prevent);
      window.removeEventListener("drop", prevent);
    };
  }, []);

  const { text, variant, Icon } = STATUS_META[status];

  return (
    <div className="flex h-screen overflow-hidden">
      <aside className="flex w-56 shrink-0 flex-col border-r bg-card">
        <div className="flex h-14 items-center border-b px-4 text-base font-semibold">
          PixelGenerator
        </div>
        <nav className="flex flex-col gap-1 p-2">
          {NAV.map(({ to, label, icon: NavIcon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2 rounded-md px-3 py-2 text-sm transition-colors",
                  isActive
                    ? "bg-accent text-accent-foreground"
                    : "text-muted-foreground hover:bg-accent/50 hover:text-accent-foreground"
                )
              }
            >
              <NavIcon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-end border-b px-4">
          <Badge variant={variant} className="gap-1.5">
            <Icon className={cn("size-3", status === "connecting" && "animate-spin")} />
            {text}
          </Badge>
        </header>
        <main className="min-h-0 flex-1 overflow-auto p-6">
          <Outlet />
        </main>
      </div>
      <TasksBar />
    </div>
  );
}
