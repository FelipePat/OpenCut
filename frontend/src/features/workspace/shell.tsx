import { Link, useLocation, useNavigate } from "@tanstack/react-router";
import {
  Bell,
  ChevronDown,
  ChevronRight,
  Clapperboard,
  FolderClosed,
  LayoutDashboard,
  Plus,
  Scissors,
  Settings2,
  Film,
  ScrollText,
  CircleHelp,
  Search,
  PanelLeft,
  Monitor,
  Circle,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useWorkspace } from "./store";
const navigation = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/projects", label: "Projects", icon: FolderClosed },
  { to: "/new-project", label: "New Project", icon: Plus },
  { to: "/editor", label: "Video Editor", icon: Clapperboard },
  { to: "/rendering", label: "Rendering", icon: Film },
  { to: "/logs", label: "Logs", icon: ScrollText },
  { to: "/settings", label: "Settings", icon: Settings2 },
] as const;
export function WorkspaceShell({ children }: { children: ReactNode }) {
  const location = useLocation();
  const navigate = useNavigate();
  const { projects, ready, connected, error } = useWorkspace();
  const [help, setHelp] = useState(false);
  const [notifications, setNotifications] = useState(false);
  const [search, setSearch] = useState("");
  const pathname = location.pathname.replace(/^\/app(?=\/|$)/, "") || "/";
  const current = navigation.find((n) => n.to === pathname)?.label ?? "Video Analysis";
  return (
    <>
      <aside className="app-sidebar">
        <Link to="/" className="sidebar-brand flex items-center gap-3 px-6 py-7">
          <span className="logo-mark">
            <Scissors size={20} />
          </span>
          <span className="brand-name text-xl font-semibold">
            OpenCut
            <span className="mt-0.5 block text-[10px] font-normal uppercase tracking-[2px] text-muted-foreground">
              Desktop
            </span>
          </span>
        </Link>
        <div className="px-5 pb-6 sidebar-label">
          <div className="flex items-center justify-between rounded-md border border-border bg-card px-3 py-2.5 text-xs">
            <span className="flex items-center gap-2">
              <Monitor size={14} className="text-muted-foreground" />
              Local workspace
            </span>
            <ChevronDown size={13} className="text-muted-foreground" />
          </div>
        </div>
        <p className="sidebar-section mb-3 px-7 text-[10px] uppercase tracking-[1.5px] text-muted-foreground">
          Workspace
        </p>
        <nav className="sidebar-nav space-y-1.5 px-4">
          {navigation.map((n) => (
            <Button
              key={n.to}
              asChild
              variant="ghost"
              className="nav-item"
              data-active={pathname === n.to}
            >
              <Link to={n.to} title={n.label} aria-label={n.label}>
                <n.icon />
                <span className="sidebar-label">{n.label}</span>
                {n.label === "Projects" && (
                  <span className="nav-count ml-auto rounded bg-secondary px-1.5 text-[10px] text-muted-foreground">
                    {projects.length}
                  </span>
                )}
              </Link>
            </Button>
          ))}
        </nav>
        <div className="sidebar-footer mt-auto px-5 pb-5">
          <div className="mb-5 rounded-md border border-border bg-background/50 p-3.5">
            <div className="flex items-center gap-2 text-xs">
              <span
                className={`size-1.5 rounded-full ${connected ? "bg-success" : "bg-destructive"}`}
              />
              {connected ? "Python engine connected" : "Python engine offline"}
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-muted-foreground">
              {connected ? "Local workspace · live API" : error || "Start the engine with `opencut ui`"}
            </p>
            <Link to="/settings" className="mt-3 flex items-center gap-1 text-[11px] text-primary">
              Engine settings
              <ChevronRight size={12} />
            </Link>
          </div>
          <Button
            variant="ghost"
            className="h-8 w-full justify-start px-2 text-xs text-muted-foreground"
            onClick={() => setHelp(true)}
          >
            <CircleHelp />
            Help & resources
          </Button>
          <div className="mt-5 flex items-center justify-between border-t border-border pt-4 text-[10px] text-muted-foreground">
            <span>OpenCut Desktop</span>
            <span>v0.1.0</span>
          </div>
        </div>
      </aside>
      <div className="app-body">
        <header className="app-topbar">
          <div className="flex items-center gap-3 text-xs">
            <PanelLeft size={16} className="text-muted-foreground" />
            <span className="text-muted-foreground">Workspace</span>
            <ChevronRight size={12} className="text-muted-foreground" />
            <span>{current}</span>
          </div>
          <div className="flex items-center gap-4">
            <form
              className="topbar-search flex h-8 items-center gap-2 rounded-md border border-border bg-card px-3"
              onSubmit={(e) => {
                e.preventDefault();
                navigate({ to: "/projects", search: { q: search } });
              }}
            >
              <Search size={13} className="text-muted-foreground" />
              <input
                aria-label="Search workspace"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search workspace..."
                className="w-36 bg-transparent text-xs outline-none"
              />
              <span className="rounded border border-border px-1 text-[10px] text-muted-foreground">
                ↵
              </span>
            </form>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Notifications"
              title="Notifications"
              onClick={() => setNotifications(true)}
            >
              <Bell className="text-muted-foreground" />
            </Button>
            <span className="h-5 border-l border-border" />
            <div className="flex size-8 items-center justify-center rounded-full bg-accent text-xs font-medium text-primary">
              OC
            </div>
          </div>
        </header>
        <main className="page-content">
          {ready ? (
            children
          ) : (
            <div role="status" aria-label="Loading workspace" className="space-y-6">
              <div className="h-10 w-56 rounded bg-muted" />
              <div className="stat-grid">
                {Array.from({ length: 4 }, (_, i) => (
                  <div key={i} className="h-36 rounded-md bg-card" />
                ))}
              </div>
            </div>
          )}
        </main>
      </div>
      <Dialog open={help} onOpenChange={setHelp}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>OpenCut Desktop</DialogTitle>
          </DialogHeader>
          <p className="text-sm leading-relaxed text-muted-foreground">
            Your local video workspace. Projects, transcription, AI analysis and rendering run
            through the OpenCut Python engine on this device. The browser talks to it over the local
            HTTP API; nothing is uploaded to a cloud service.
          </p>
          <a
            href="https://github.com/FelipePat/OpenCut"
            target="_blank"
            rel="noreferrer"
            className="text-primary"
          >
            View the OpenCut project ↗
          </a>
        </DialogContent>
      </Dialog>
      <Dialog open={notifications} onOpenChange={setNotifications}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Notifications</DialogTitle>
          </DialogHeader>
          <div className="flex items-center gap-3 py-5">
            <Circle size={18} className={connected ? "text-primary" : "text-destructive"} />
            <div>
              <p>{connected ? "Local engine connected" : "Local engine offline"}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {connected
                  ? "Processing jobs and preferences stay on this device."
                  : error || "Start the Python engine with `opencut ui`."}
              </p>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
