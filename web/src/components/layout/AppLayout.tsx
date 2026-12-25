import { Badge } from "@/components/ui/badge";
import TasksBar from "@/components/layout/TasksBar";
import { cn } from "@/lib/utils";
import { useBackendStore } from "@/stores/backend";
import { useSettingsStore } from "@/stores/settings";
import { useTasksStore } from "@/stores/tasks";
import { Database, FlaskConical, Loader2, Settings, Sparkles, Wifi, WifiOff } from "lucide-react";
import { useEffect } from "react";
import { NavLink, Outlet } from "react-router-dom";

const NAV = [
  { to: "/datasets", label: "数据集", icon: Database },
  { to: "/training", label: "训练", icon: FlaskConical },
  { to: "/generate", label: "出图", icon: Sparkles },
];

const navCls = ({ isActive }: { isActive: boolean }) =>
  cn(
    "flex w-full flex-col items-center gap-1 rounded-lg px-1 py-2.5 text-xs transition-colors",
    isActive
      ? "bg-accent text-accent-foreground"
      : "text-muted-foreground hover:bg-accent/50 hover:text-accent-foreground"
  );

const STATUS_META = {
  online: { text: "后端已连接", variant: "secondary" as const, Icon: Wifi },
  offline: { text: "后端未连接", variant: "destructive" as const, Icon: WifiOff },
  connecting: { text: "连接中", variant: "outline" as const, Icon: Loader2 },
};

export default function AppLayout() {
  const { status, check } = useBackendStore();
  const connectTasks = useTasksStore((s) => s.connect);
  const loadSettings = useSettingsStore((s) => s.load);

  useEffect(() => {
    check();
    connectTasks();
    void loadSettings();
    const timer = setInterval(check, 5000);
    return () => clearInterval(timer);
  }, [check, connectTasks, loadSettings]);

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
    <div className="flex h-screen flex-col overflow-hidden">
      <header className="flex h-14 shrink-0 items-center justify-end border-b px-4">
        <Badge variant={variant} className="gap-1.5">
          <Icon className={cn("size-3", status === "connecting" && "animate-spin")} />
          {text}
        </Badge>
      </header>
      <div className="flex min-h-0 flex-1">
        <aside className="flex w-16 shrink-0 flex-col border-r bg-card">
          <nav className="flex flex-col items-center gap-1 p-2">
            {NAV.map(({ to, label, icon: NavIcon }) => (
              <NavLink key={to} to={to} className={navCls}>
                <NavIcon className="size-5" />
                {label}
              </NavLink>
            ))}
          </nav>
          <nav className="mt-auto flex flex-col items-center gap-1 p-2">
            <NavLink to="/settings" className={navCls}>
              <Settings className="size-5" />
              设置
            </NavLink>
          </nav>
        </aside>
        <main className="min-w-0 flex-1 overflow-auto p-6">
          <Outlet />
        </main>
      </div>
      <TasksBar />
    </div>
  );
}
