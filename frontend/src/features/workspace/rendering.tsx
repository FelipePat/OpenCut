import { useEffect, useState } from "react";
import { Link } from "@tanstack/react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Download,
  Film,
  HardDrive,
  ArrowUpRight,
  FolderOpen,
  LoaderCircle,
  RefreshCw,
  CircleAlert,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { api, type ApiFormat } from "./api";
import { useWorkspace } from "./store";
import { formatDuration, jobStatusLabel } from "./model";
import { PageHeading, Status } from "./shared";
import { queryKeys, useJobs, useProjectDetail, useProjectEvents } from "./queries";

function errorText(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

export function Rendering({ projectId }: { projectId?: string }) {
  const { projects } = useWorkspace();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState(projectId ?? projects[0]?.id ?? "");
  const [format, setFormat] = useState<ApiFormat>("9:16");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [compile, setCompile] = useState(true);
  const [transition, setTransition] = useState<"cut" | "fade">("cut");
  const [transitionSeconds, setTransitionSeconds] = useState("0.4");
  const detailQuery = useProjectDetail(selected || undefined);
  useProjectEvents(selected || undefined);
  const jobsQuery = useJobs();
  const detail = detailQuery.data;
  const allJobs = jobsQuery.data ?? [];
  const projectJobs = detail?.jobs ?? [];
  const renderJob = projectJobs.find((job) => job.kind === "render");
  const activeRender =
    renderJob && (renderJob.status === "queued" || renderJob.status === "running")
      ? renderJob
      : undefined;
  const candidates = detail?.candidates ?? [];
  const selectedCandidates = candidates.filter((candidate) => selectedIds.has(candidate.id));
  const projectName = (id: string) => projects.find((project) => project.id === id)?.name ?? id;

  useEffect(() => {
    if (!selected && projects[0]) setSelected(projects[0].id);
  }, [projects, selected]);

  useEffect(() => {
    if (!detail) return;
    setFormat(detail.settings.default_format);
    setTransition(detail.settings.compilation_transition === "fade" ? "fade" : "cut");
    setTransitionSeconds(String(detail.settings.compilation_transition_s));
    const approved = new Set(
      detail.candidates
        .filter((candidate) => candidate.status === "approved")
        .map((candidate) => candidate.id),
    );
    setSelectedIds(approved);
  }, [detail?.project_id]);

  async function refresh() {
    if (!selected) return;
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.project(selected) }),
      queryClient.invalidateQueries({ queryKey: queryKeys.jobs() }),
      queryClient.invalidateQueries({ queryKey: queryKeys.projects }),
    ]);
  }

  const render = useMutation({
    mutationFn: () =>
      api.renderProject(selected, {
        candidate_ids: selectedCandidates.map((candidate) => candidate.id),
        format,
        compile,
        order: selectedCandidates.map((candidate) => candidate.id),
        transition,
        transition_s: Number(transitionSeconds) || 0.4,
      }),
    onSuccess: async () => {
      await refresh();
      toast.success(
        compile ? "Render queued with a long-form compilation." : "Render queued in the local engine.",
      );
    },
    onError: (error) => toast.error(errorText(error, "Could not start render.")),
  });

  function toggleCandidate(id: string) {
    setSelectedIds((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const error = detailQuery.error instanceof Error ? detailQuery.error.message : null;

  return (
    <>
      <PageHeading
        title="Rendering"
        description="The final step between a great moment and a great video."
        action={false}
      />
      <div className="form-grid grid grid-cols-[minmax(0,1fr)_320px] gap-8">
        <div>
          <div className="section-heading">
            <h2>Processing history</h2>
            <span className="text-xs text-muted-foreground">
              {allJobs.length ? `${allJobs.length} local jobs` : "No jobs yet"}
            </span>
          </div>
          <div className="table-container rounded-md border border-border">
            <table className="render-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Stage</th>
                  <th>Status</th>
                  <th>Updated</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {allJobs.map((job) => (
                  <tr key={job.id}>
                    <td>
                      <div className="flex items-center gap-2.5">
                        <span className="rounded bg-secondary p-2 text-muted-foreground">
                          <Film size={14} />
                        </span>
                        <span className="max-w-44 truncate">{projectName(job.project_id)}</span>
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
                      <Button asChild variant="ghost" size="icon">
                        <Link
                          to="/editor"
                          search={{ project: job.project_id }}
                          aria-label={`Edit ${projectName(job.project_id)}`}
                        >
                          <ArrowUpRight />
                        </Link>
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!allJobs.length && (
              <p className="p-10 text-center text-muted-foreground">No render jobs yet.</p>
            )}
          </div>
          <div className="mt-8 border-t border-border pt-6">
            <div className="section-heading">
              <h2>Render queue</h2>
              {activeRender && <LoaderCircle size={16} className="animate-spin text-primary" />}
            </div>
            {activeRender ? (
              <div className="rounded-md border border-primary/30 bg-primary/5 p-4">
                <div className="mb-3 flex justify-between text-xs">
                  <span>{activeRender.stage}</span>
                  <span className="text-primary">{Math.round(activeRender.progress)}%</span>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${activeRender.progress}%` }} />
                </div>
                <p className="mt-3 text-[10px] text-muted-foreground">
                  {activeRender.message || "The local engine is rendering."}
                </p>
              </div>
            ) : (
              <div className="empty-state border border-dashed border-border">
                <Film className="mx-auto mb-4" size={28} />
                <p className="text-sm text-foreground">Your queue is clear</p>
                <p className="mt-2 text-xs">
                  Select approved clips and start an export when you are ready.
                </p>
              </div>
            )}
            {projectJobs.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-2 text-[10px] text-muted-foreground">
                {projectJobs.slice(0, 4).map((job) => (
                  <span key={job.id} className="rounded border border-border px-2 py-1">
                    {job.kind} · {jobStatusLabel(job.status)}
                  </span>
                ))}
              </div>
            )}
          </div>
          {detail?.render_artifacts.length ? (
            <div className="mt-8 border-t border-border pt-6">
              <h2 className="mb-4 text-sm font-medium">Downloads</h2>
              <div className="grid gap-2 sm:grid-cols-2">
                {detail.render_artifacts
                  .filter((artifact) => artifact.label === "MP4" || artifact.label === "SRT")
                  .map((artifact) => (
                    <a
                      key={`${artifact.candidate_id}-${artifact.format}-${artifact.label}`}
                      href={artifact.url}
                      className="flex items-center justify-between gap-3 rounded-md border border-border px-3 py-2.5 text-xs hover:border-primary/50"
                      download
                    >
                      <span className="min-w-0 truncate">
                        {artifact.candidate_id} · {artifact.format} · {artifact.label}
                      </span>
                      <Download size={14} className="shrink-0 text-primary" />
                    </a>
                  ))}
              </div>
            </div>
          ) : null}
        </div>
        <aside className="border-l border-border pl-7 max-[760px]:border-0 max-[760px]:pl-0">
          <h2 className="mb-6 text-base font-medium">Export settings</h2>
          {error && (
            <p className="mb-4 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {error}
            </p>
          )}
          <div className="field">
            <label htmlFor="export-project">Project</label>
            <select
              id="export-project"
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
            >
              {projects.map((p) => (
                <option value={p.id} key={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="format">Format</label>
            <select
              id="format"
              value={format}
              onChange={(e) => setFormat(e.target.value === "16:9" ? "16:9" : "9:16")}
            >
              <option value="9:16">9:16 · Shorts</option>
              <option value="16:9">16:9 · Long-form</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="transition">Compilation transition</label>
            <select
              id="transition"
              value={transition}
              onChange={(e) => setTransition(e.target.value === "fade" ? "fade" : "cut")}
            >
              <option value="cut">Hard cut</option>
              <option value="fade">Fade</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="transition-seconds">Transition seconds</label>
            <input
              id="transition-seconds"
              type="number"
              min="0.1"
              max="5"
              step="0.1"
              value={transitionSeconds}
              onChange={(e) => setTransitionSeconds(e.target.value)}
            />
          </div>
          <div className="my-5 flex items-center justify-between gap-4 border-t border-border pt-5">
            <div>
              <p className="text-xs font-medium">Long-form compilation</p>
              <p className="mt-1 text-[10px] text-muted-foreground">
                Joins selected clips in order.
              </p>
            </div>
            <Switch checked={compile} onCheckedChange={setCompile} aria-label="Compile long-form video" />
          </div>
          <div className="mb-5">
            <div className="mb-3 flex items-center justify-between">
              <p className="text-xs font-medium">Clips</p>
              <span className="text-[10px] text-muted-foreground">
                {selectedIds.size}/{candidates.length} selected
              </span>
            </div>
            <div className="max-h-56 space-y-2 overflow-auto pr-1">
              {candidates.map((candidate, index) => (
                <label
                  key={candidate.id}
                  className="flex cursor-pointer items-start gap-2.5 rounded border border-border px-2.5 py-2 text-[11px]"
                >
                  <input
                    type="checkbox"
                    className="mt-0.5 accent-[var(--primary)]"
                    checked={selectedIds.has(candidate.id)}
                    onChange={() => toggleCandidate(candidate.id)}
                  />
                  <span className="min-w-0">
                    <span className="block truncate">
                      {String(index + 1).padStart(2, "0")} · {candidate.title || "Untitled cut"}
                    </span>
                    <span className="mt-1 block text-[10px] text-muted-foreground">
                      {formatDuration(candidate.duration)} · {Math.round(candidate.score)} score
                    </span>
                  </span>
                </label>
              ))}
              {!candidates.length && (
                <p className="text-[10px] leading-relaxed text-muted-foreground">
                  No cuts available. Run analysis and approve clips in the editor first.
                </p>
              )}
            </div>
          </div>
          <div className="mb-6 border-t border-border pt-5">
            <p className="mb-2 text-xs text-muted-foreground">Output folder</p>
            <p className="break-all text-xs leading-relaxed">
              {detail ? `${detail.workspace_dir}/exports` : "—"}
            </p>
            <Button asChild variant="link" className="mt-3 h-auto p-0 text-xs">
              <Link to="/editor" search={{ project: selected }}>
                <FolderOpen />
                Review clips
              </Link>
            </Button>
          </div>
          <Button
            className="w-full"
            disabled={!detail || selectedIds.size === 0 || render.isPending || Boolean(activeRender)}
            onClick={() => render.mutate()}
          >
            {render.isPending ? <LoaderCircle className="animate-spin" /> : <Download />}
            {activeRender ? "Rendering..." : `Export ${selectedIds.size} clips`}
          </Button>
          {detailQuery.isError && (
            <Button
              variant="outline"
              className="mt-3 w-full"
              onClick={() => void detailQuery.refetch()}
            >
              <RefreshCw />
              Retry connection
            </Button>
          )}
          <p className="mt-4 flex items-center gap-2 text-[10px] text-muted-foreground">
            <HardDrive size={12} />
            Rendered locally. Never uploaded.
          </p>
          {detail?.status === "failed" && (
            <p className="mt-3 flex items-start gap-2 text-[10px] text-destructive">
              <CircleAlert size={12} className="mt-0.5 shrink-0" />
              This project has a failed pipeline step. Check the analysis page for details.
            </p>
          )}
        </aside>
      </div>
    </>
  );
}
