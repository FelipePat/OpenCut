import { Link } from "@tanstack/react-router";
import {
  ArrowUpRight,
  ArrowRight,
  FolderClosed,
  Film,
  Scissors,
  Clock3,
  Check,
  Upload,
  Sparkles,
  MoreHorizontal,
  CheckCheck,
  HardDrive,
  WandSparkles,
  Play,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "./store";
import { PageHeading, ProjectCard, EmptyProjects, Status } from "./shared";
export function Dashboard() {
  const { projects } = useWorkspace();
  const cuts = projects.reduce((sum, p) => sum + p.cuts, 0);
  const ready = projects.filter((p) => p.status === "Ready");
  const stats = [
    {
      label: "Total projects",
      value: projects.length,
      icon: FolderClosed,
      note: "In your workspace",
      color: "text-primary",
    },
    {
      label: "Videos processed",
      value: ready.length,
      icon: Film,
      note: "Ready for your next edit",
      color: "text-info",
    },
    {
      label: "Cuts discovered",
      value: cuts,
      icon: Scissors,
      note: "Moments worth sharing",
      color: "text-success",
    },
    {
      label: "Time saved",
      value: projects.some(p => p.demo) ? "6.2" : "0",
      suffix: "hrs",
      icon: Clock3,
      note: "Estimated · demo projects",
      color: "text-warning",
    },
  ];
  return (
    <>
      <PageHeading
        title="Welcome back, creator"
        description="Less time editing. More time creating."
      />
      <div className="stat-grid mb-9">
        {stats.map((s) => (
          <div className="stat-card" key={s.label}>
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>{s.label}</span>
              <s.icon size={17} className={s.color} />
            </div>
            <div className="mt-4 flex items-baseline gap-2">
              <span className="text-[30px] font-semibold leading-none">{s.value}</span>
              {s.suffix && <span className="text-sm text-muted-foreground">{s.suffix}</span>}
            </div>
            <p className="mt-3 text-[10px] text-muted-foreground">{s.note}</p>
          </div>
        ))}
      </div>
      <div className="dashboard-grid">
        <div className="min-w-0">
          <section>
            <div className="section-heading">
              <div className="flex items-center gap-2">
                <h2>Recent projects</h2>
                <span className="rounded border border-border px-1.5 py-0.5 text-[10px] text-muted-foreground">
                  {projects.length}
                </span>
              </div>
              <Button asChild variant="ghost" size="sm" className="text-muted-foreground">
                <Link to="/projects">
                  View all projects
                  <ArrowRight />
                </Link>
              </Button>
            </div>
            {projects.length ? (
              <div className="project-grid">
                {projects.slice(0, 3).map((p) => (
                  <ProjectCard project={p} key={p.id} />
                ))}
              </div>
            ) : (
              <EmptyProjects />
            )}
          </section>
          <section className="mt-9">
            <div className="section-heading">
              <h2>Recent processing</h2>
              <Button asChild variant="ghost" size="sm" className="text-muted-foreground">
                <Link to="/rendering">
                  View history
                  <ArrowRight />
                </Link>
              </Button>
            </div>
            <div className="table-container overflow-hidden rounded-md border border-border">
              <table className="render-table">
                <thead>
                  <tr>
                    <th>Project</th>
                    <th>Output</th>
                    <th>Status</th>
                    <th>Time</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {projects.slice(0, 3).map((p) => (
                    <tr key={p.id}>
                      <td>
                        <div className="flex items-center gap-2.5">
                          <span className="rounded bg-secondary p-2 text-muted-foreground">
                            <Film size={14} />
                          </span>
                          <span className="max-w-44 truncate">{p.name}</span>
                        </div>
                      </td>
                      <td className="text-muted-foreground">{p.cuts} clips</td>
                      <td>
                        <Status status={p.status === "Ready" ? "Completed" : p.status} />
                      </td>
                      <td className="text-muted-foreground">
                        {p.status === "Draft" ? "—" : p.status === "Analyzing" ? "Demo preview" : "2m 34s"}
                      </td>
                      <td>
                        <Button asChild size="icon" variant="ghost" className="size-6">
                          <Link
                            to={p.status === "Analyzing" ? "/analysis" : "/editor"}
                            search={{ project: p.id }}
                            aria-label={`View processing ${p.name}`}
                          >
                            <ArrowUpRight />
                          </Link>
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!projects.length && (
                <p className="p-8 text-center text-sm text-muted-foreground">
                  No processing history.
                </p>
              )}
            </div>
            <div className="mt-5 flex items-center gap-2 text-[10px] text-muted-foreground">
              <HardDrive size={12} />
              <span>Everything stays on your device.</span>
              <span className="mx-1">·</span>
              <span>No cloud uploads. Your content, your control.</span>
            </div>
          </section>
          <section className="mt-9 border-t border-border pt-6">
            <div className="flex items-center justify-between gap-4">
              <div className="flex items-center gap-4">
                <div className="grid size-10 place-items-center rounded-md border border-border bg-card text-primary">
                  <WandSparkles size={20} />
                </div>
                <div>
                  <h3 className="text-[13px] font-medium">
                    Your next great clip is already in your video.
                  </h3>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Start a project and find the moments that matter.
                  </p>
                </div>
              </div>
              <Button asChild variant="outline" size="sm">
                <Link to="/new-project">
                  Let's create
                  <ArrowUpRight />
                </Link>
              </Button>
            </div>
          </section>
        </div>
        <aside className="activity-column border-l border-border pl-6 max-[1200px]:border-l-0 max-[1200px]:pl-0">
          <section>
            <div className="section-heading">
              <h2>Activity</h2>
              <span className="text-[10px] text-muted-foreground">Demo workspace</span>
            </div>
            <div className="mt-6">
              {[
                {
                  icon: Check,
                  color: "text-success",
                  title: "Processing completed",
                  text: "Beyond the mountains",
                  extra: "8 clips ready to edit",
                  time: "12 minutes ago",
                },
                {
                  icon: Scissors,
                  color: "text-primary",
                  title: "12 moments discovered",
                  text: "The Creative Podcast · Ep. 24",
                  extra: "Analysis completed",
                  time: "38 minutes ago",
                },
                {
                  icon: Sparkles,
                  color: "text-primary",
                  title: "Analysis in progress",
                  text: "Tokyo after hours",
                  extra: "Finding the best moments",
                  time: "1 hour ago",
                },
                {
                  icon: Upload,
                  color: "text-info",
                  title: "New project created",
                  text: "A quieter kind of adventure",
                  extra: "Video imported successfully",
                  time: "Yesterday",
                },
              ].map((a) => (
                <div className="activity-item" key={a.title}>
                  <span className={`activity-icon ${a.color}`}>
                    <a.icon />
                  </span>
                  <div className="min-w-0">
                    <p className="text-xs font-medium">{a.title}</p>
                    <p className="mt-1.5 truncate text-[11px] text-muted-foreground">{a.text}</p>
                    <p className="mt-1 text-[10px] text-muted-foreground">{a.extra}</p>
                    <p className="mt-2 text-[10px] text-muted-foreground/60">{a.time}</p>
                  </div>
                </div>
              ))}
            </div>
          </section>
          <section className="mt-5 border-t border-border pt-6">
            <div className="section-heading">
              <h2>Workspace overview</h2>
              <HardDrive size={15} className="text-muted-foreground" />
            </div>
            <div className="space-y-4 text-xs">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Storage</span>
                <span>Local device</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Engine</span>
                <span className="text-warning">Not connected</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Workspace</span>
                <span className="text-success">Ready</span>
              </div>
            </div>
            <div className="mt-6 flex items-center gap-2 rounded-md border border-border px-3 py-3 text-[10px] text-muted-foreground">
              <CheckCheck size={14} className="text-success" />
              Local-first. Always private.
            </div>
          </section>
        </aside>
      </div>
    </>
  );
}
