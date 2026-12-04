import { Link } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Check,
  Circle,
  LoaderCircle,
  Cpu,
  ArrowRight,
  FileVideo,
  RefreshCw,
  CircleAlert,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { api } from "./api";
import { useWorkspace } from "./store";
import { analysisSteps, statusLabel } from "./model";
import { PageHeading, Status } from "./shared";
import { ProjectImage } from "./project-image";
import { RightsPanel } from "./rights";
import { queryKeys, useProjectDetail, useProjectEvents } from "./queries";

function providerLabel(provider: string): string {
  const p = provider.toLowerCase();
  if (p === "gemini") return "gemini";
  if (p === "ollama" || p === "lmstudio" || p === "local") return `local:${p}`;
  if (p === "fallback") return "fallback heurístico";
  return p;
}

export function Analysis({ projectId }: { projectId?: string }) {
  const { projects } = useWorkspace();
  const id = projectId ?? projects[0]?.id;
  const queryClient = useQueryClient();
  const projectQuery = useProjectDetail(id);
  useProjectEvents(id);
  const [busy, setBusy] = useState(false);
  const detail = projectQuery.data;
  const project = projects.find((p) => p.id === id);
  const jobs = detail?.jobs ?? [];
  const latest = jobs[0];
  const running = latest?.status === "queued" || latest?.status === "running";
  const failed = latest?.status === "failed";
  const completed =
    !running &&
    Boolean(detail) &&
    ["analyzed", "reviewed", "rendered"].includes(detail?.status ?? "");
  const progress = running
    ? Math.round(latest?.progress ?? 0)
    : completed
      ? 100
      : failed
        ? Math.round(latest?.progress ?? 0)
        : 0;
  const activeIndex =
    progress >= 100 ? analysisSteps.length : Math.min(analysisSteps.length - 1, Math.floor(progress / 20));

  async function startAnalysis() {
    if (!id) return;
    setBusy(true);
    try {
      await api.runPipeline(id, { approve_all: false, skip_render: true });
      await queryClient.invalidateQueries({ queryKey: queryKeys.project(id) });
      await queryClient.invalidateQueries({ queryKey: queryKeys.jobs(id) });
      toast.success("Analysis queued in the local engine.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not start analysis.");
    } finally {
      setBusy(false);
    }
  }

  const error = projectQuery.error instanceof Error ? projectQuery.error.message : null;

  return (
    <>
      <PageHeading
        title="Video analysis"
        description={detail?.title ?? project?.name ?? "Prepare your video for analysis."}
        action={false}
      />
      {detail?.analysis?.provider ? (
        <div
          className="mx-auto mt-3 max-w-3xl text-xs text-muted-foreground"
          aria-label="Analysis provider"
        >
          Curadoria:{" "}
          <span className="rounded bg-muted px-1.5 py-0.5 font-medium">
            {providerLabel(detail.analysis.provider)}
          </span>
        </div>
      ) : null}
      {!id ? (
        <div className="empty-state">
          No project selected.
          <Button asChild className="mt-5">
            <Link to="/new-project">New Project</Link>
          </Button>
        </div>
      ) : projectQuery.isLoading ? (
        <div className="mx-auto max-w-3xl space-y-5" role="status" aria-label="Loading analysis">
          <div className="h-20 rounded-md bg-card" />
          <div className="h-4 w-2/3 rounded bg-muted" />
          <div className="h-48 rounded-md bg-card" />
        </div>
      ) : error || !detail ? (
        <div className="empty-state">
          <CircleAlert className="mx-auto mb-4 text-destructive" />
          <h2 className="text-base text-foreground">Could not load this project</h2>
          <p className="mt-2">{error ?? "The project was not found."}</p>
          <Button className="mt-5" onClick={() => void projectQuery.refetch()}>
            <RefreshCw />
            Retry
          </Button>
        </div>
      ) : (
        <div className="mx-auto max-w-3xl">
          <div className="mb-8 flex items-center gap-4 border-b border-border pb-6">
            <ProjectImage
              image={detail.thumbnail_url ?? ""}
              name={detail.title}
              className="h-16 w-28 rounded-md object-cover"
            />
            <div className="min-w-0">
              <div className="flex items-center gap-3">
                <h2 className="truncate text-base font-medium">{detail.title}</h2>
                <Status status={statusLabel(detail.status)} />
              </div>
              <p className="mt-2 flex items-center gap-2 truncate text-xs text-muted-foreground">
                <FileVideo size={13} />
                {detail.source.title || detail.source.origin}
              </p>
              <p className="mt-1 text-[10px] text-muted-foreground">
                {detail.candidates.length} cuts discovered · {detail.workspace_dir}
              </p>
            </div>
          </div>
          <div className="mb-8">
            <div className="mb-3 flex justify-between gap-4 text-sm">
              <span>
                {running
                  ? latest?.stage || "Processing"
                  : completed
                    ? "Analysis completed"
                    : failed
                      ? "Analysis failed"
                      : "Ready to start"}
              </span>
              <span className={failed ? "text-destructive" : "text-primary"}>{progress}%</span>
            </div>
            <div className="progress-track">
              <div
                className={`progress-fill ${failed ? "bg-destructive" : ""}`}
                style={{ width: `${progress}%` }}
              />
            </div>
            <div className="mt-3 flex justify-between text-xs text-muted-foreground">
              <span>{latest?.message || (running ? "The local engine is working." : "Project saved locally")}</span>
              <span>{latest ? new Date(latest.updated_at).toLocaleTimeString() : "—"}</span>
            </div>
          </div>
          <div className="space-y-1">
            {analysisSteps.map((step, i) => {
              const stepDone = progress >= 100 || i < activeIndex;
              const stepActive = running && i === activeIndex;
              return (
                <div key={step} className="flex items-center gap-4 border-b border-border py-4">
                  <span
                    className={`grid size-8 place-items-center rounded-full ${
                      stepDone
                        ? "bg-success/10 text-success"
                        : stepActive
                          ? "bg-primary/15 text-primary"
                          : "bg-secondary text-muted-foreground"
                    }`}
                  >
                    {stepDone ? (
                      <Check size={16} />
                    ) : stepActive ? (
                      <LoaderCircle size={16} className="animate-spin" />
                    ) : (
                      <Circle size={14} />
                    )}
                  </span>
                  <span className="flex-1 text-sm">{step}</span>
                  <span className="text-xs text-muted-foreground">
                    {stepDone ? "Completed" : stepActive ? "Running" : "Pending"}
                  </span>
                </div>
              );
            })}
          </div>
          {latest?.logs.length ? (
            <section className="mt-7">
              <div className="section-heading">
                <h2>Engine log</h2>
                <span className="text-[10px] text-muted-foreground">{latest.logs.length} lines</span>
              </div>
              <pre className="job-log">{latest.logs.slice(-80).join("\n")}</pre>
            </section>
          ) : null}
          <RightsPanel projectId={id} />
          <div
            className={`mt-7 flex items-start gap-3 rounded-md border p-4 ${
              error
                ? "border-destructive/30 bg-destructive/5"
                : "border-success/20 bg-success/5"
            }`}
          >
            <Cpu
              size={18}
              className={`mt-0.5 shrink-0 ${error ? "text-destructive" : "text-success"}`}
            />
            <div>
              <p className="text-sm font-medium">
                {error ? "Local engine unavailable" : "Local engine connected"}
              </p>
              <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                {error
                  ? error
                  : "Transcription, AI analysis and rendering run inside the OpenCut Python engine. The browser only observes progress over SSE."}
              </p>
              {error && (
                <Button asChild variant="link" className="mt-2 h-auto p-0 text-xs">
                  <Link to="/settings">
                    Open engine settings
                    <ArrowRight />
                  </Link>
                </Button>
              )}
            </div>
          </div>
          {failed && latest?.error && (
            <p className="mt-4 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {latest.error}
            </p>
          )}
          <div className="mt-6 flex flex-wrap justify-end gap-3">
            {!completed && !running && (
              <Button onClick={() => void startAnalysis()} disabled={busy}>
                {busy ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
                {failed ? "Retry analysis" : "Start analysis"}
              </Button>
            )}
            {completed && (
              <>
                <Button asChild variant="outline">
                  <Link to="/rendering" search={{ project: id }}>
                    Rendering
                    <ArrowRight />
                  </Link>
                </Button>
                <Button asChild>
                  <Link to="/editor" search={{ project: id }}>
                    Review cuts
                    <ArrowRight />
                  </Link>
                </Button>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
