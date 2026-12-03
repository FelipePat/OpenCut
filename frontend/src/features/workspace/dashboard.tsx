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
  HardDrive,
  WandSparkles,
  RefreshCw,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "./store";
import { PageHeading, ProjectCard, EmptyProjects, Status } from "./shared";
import { useConfig, useJobs } from "./queries";
import { jobStatusLabel } from "./model";

function jobIcon(kind: string) {
  if (kind === "render") return Film;
  if (kind === "ingest") return Upload;
  if (kind === "transcribe") return Scissors;
  return Sparkles;
}

function jobTitle(kind: string, status: string) {
  if (status === "failed") return "Processing failed";
  if (status === "queued") return "Job queued";
  if (status === "running") return "Processing in progress";
  if (kind === "render") return "Render completed";
  if (kind === "ingest") return "Video imported";
  if (kind === "transcribe") return "Transcription completed";
  return "Analysis completed";
}

function jobLink(kind: string, projectId: string) {
  if (kind === "ingest" || kind === "transcribe" || kind === "analyze" || kind === "run") {
    return { to: "/analysis" as const, search: { project: projectId } };
  }
  return { to: "/editor" as const, search: { project: projectId } };
}

export function Dashboard() {
  const { projects, connected, error, refresh } = useWorkspace();
  const jobsQuery = useJobs();
  const configQuery = useConfig();
  const jobs = jobsQuery.data ?? [];
  const cuts = projects.reduce((sum, p) => sum + p.cuts, 0);
  const ready = projects.filter((p) => p.status === "Ready");
  const activeJobs = jobs.filter((job) => job.status === "queued" || job.status === "running");
  const projectName = (id: string) => projects.find((p) => p.id === id)?.name ?? id;
  const stats = [
    {
      label: "Total projects",
      value: projects.length,
      icon: FolderClosed,
      note: "In your local workspace",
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
      label: "Active jobs",
      value: activeJobs.length,
      icon: Clock3,
      note: activeJobs.length ? "Running in the local engine" : "Engine idle",
      color: "text-warning",
    },
  ];
  return (
    <>
      <PageHeading
        title="Welcome back, creator"
        description="Less time editing. More time creating."
      />
      {error && (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          <span>{error}</span>
          <Button variant="outline" size="sm" onClick={() => void refresh()}>
            <RefreshCw />
            Retry
          </Button>
        </div>
      )}
      <div className="stat-grid mb-9">
        {stats.map((s) => (
          <div className="stat-card" key={s.label}>
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>{s.label}</span>
              <s.icon size={17} className={s.color} />
            </div>
            <div className="mt-4 flex items-baseline gap-2">
              <span className="text-[30px] font-semibold leading-none">{s.value}</span>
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
                    <th>Stage</th>
                    <th>Status</th>
                    <th>Time</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {jobs.slice(0, 3).map((job) => (
                    <tr key={job.id}>
                      <td>
                        <div className="flex items-center gap-2.5">
                          <span className="rounded bg-secondary p-2 text-muted-foreground">
                            <Film size={14} />
                          </span>
                          <span className="max-w-44 truncate">
                            {projectName(job.project_id)}
                          </span>
                        </div>
                      </td>
                      <td className="text-muted-foreground">{job.stage}</td>
                      <td>
                        <Status status={jobStatusLabel(job.status)} />
                      </td>
                      <td className="text-muted-foreground">
                        {new Date(job.updated_at).toLocaleString()}
                      </td>
                      <td>
                        <Button asChild size="icon" variant="ghost" className="size-6">
                          <Link
                            {...jobLink(job.kind, job.project_id)}
                            aria-label={`View job ${job.id}`}
                          >
                            <ArrowUpRight />
                          </Link>
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!jobs.length && (
                <p className="p-8 text-center text-sm text-muted-foreground">
                  No processing history yet. Create a project to start the local pipeline.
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
              <span className="text-[10px] text-muted-foreground">
                {jobs.length ? `${jobs.length} jobs` : "No jobs yet"}
              </span>
            </div>
            <div className="mt-6">
              {jobs.slice(0, 4).map((job) => {
                const Icon = jobIcon(job.kind);
                return (
                  <div className="activity-item" key={job.id}>
                    <span
                      className={`activity-icon ${
                        job.status === "failed" ? "text-destructive" : "text-primary"
                      }`}
                    >
                      {job.status === "done" ? <Check /> : <Icon />}
                    </span>
                    <div className="min-w-0">
                      <p className="text-xs font-medium">
                        {jobTitle(job.kind, job.status)}
                      </p>
                      <p className="mt-1.5 truncate text-[11px] text-muted-foreground">
                        {projectName(job.project_id)}
                      </p>
                      <p className="mt-1 text-[10px] text-muted-foreground">
                        {job.message || job.stage}
                      </p>
                      <p className="mt-2 text-[10px] text-muted-foreground/60">
                        {new Date(job.updated_at).toLocaleString()}
                      </p>
                    </div>
                  </div>
                );
              })}
              {!jobs.length && (
                <p className="text-xs leading-relaxed text-muted-foreground">
                  Activity will appear here when the Python engine starts processing a project.
                </p>
              )}
            </div>
          </section>
          <section className="mt-5 border-t border-border pt-6">
            <div className="section-heading">
              <h2>Workspace overview</h2>
              <HardDrive size={15} className="text-muted-foreground" />
            </div>
            <div className="space-y-4 text-xs">
              <div className="flex justify-between gap-4">
                <span className="text-muted-foreground">Storage</span>
                <span>Local device</span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-muted-foreground">Engine</span>
                <span className={connected ? "text-success" : "text-destructive"}>
                  {connected ? "Connected" : "Offline"}
                </span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-muted-foreground">LLM</span>
                <span className="truncate">{configQuery.data?.llm_provider ?? "—"}</span>
              </div>
              <div className="flex justify-between gap-4">
                <span className="text-muted-foreground">Workspace</span>
                <span className="max-w-44 truncate text-right">
                  {configQuery.data?.workspaces_dir ?? "—"}
                </span>
              </div>
            </div>
            <div className="mt-6 flex items-center gap-2 rounded-md border border-border px-3 py-3 text-[10px] text-muted-foreground">
              <Check size={14} className="text-success" />
              Local-first. Always private.
            </div>
          </section>
        </aside>
      </div>
    </>
  );
}
