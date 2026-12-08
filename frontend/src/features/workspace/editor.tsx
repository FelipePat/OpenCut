import { Link } from "@tanstack/react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import {
  SkipBack,
  SkipForward,
  Scissors,
  Download,
  Film,
  ArrowRight,
  Captions,
  Ratio,
  Check,
  X,
  LoaderCircle,
  RefreshCw,
  Save,
  CircleAlert,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { api, type ApiCandidateStatus, type ApiFormat } from "./api";
import { useWorkspace } from "./store";
import { formatDuration, statusLabel } from "./model";
import { EmptyProjects, Status } from "./shared";
import { ProjectImage } from "./project-image";
import { queryKeys, useProjectDetail, useProjectEvents } from "./queries";
import { SubtitleEditor } from "./subtitle-editor";

function candidateStatusLabel(status: ApiCandidateStatus): string {
  switch (status) {
    case "approved":
      return "Approved";
    case "rejected":
      return "Rejected";
    case "rendered":
      return "Rendered";
    default:
      return "Suggested";
  }
}

function errorText(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

function ClipPlayer({
  src,
  start,
  end,
  poster,
  vertical,
}: {
  src: string;
  start?: number | undefined;
  end?: number | undefined;
  poster?: string | undefined;
  vertical: boolean;
}) {
  const video = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    const element = video.current;
    if (!element) return;
    element.pause();
    const target = start ?? 0;
    if (Number.isFinite(target)) element.currentTime = target;
  }, [src, start]);

  function handleTimeUpdate() {
    const element = video.current;
    if (!element || end === undefined) return;
    if (element.currentTime >= end) {
      element.pause();
      element.currentTime = start ?? 0;
    }
  }

  return (
    <video
      ref={video}
      src={src}
      poster={poster}
      controls
      playsInline
      preload="metadata"
      onTimeUpdate={handleTimeUpdate}
      className={`editor-preview ${vertical ? "editor-preview-vertical" : ""}`}
    />
  );
}

export function Editor({ projectId }: { projectId?: string }) {
  const { projects } = useWorkspace();
  const id = projectId ?? projects[0]?.id;
  const queryClient = useQueryClient();
  const projectQuery = useProjectDetail(id);
  useProjectEvents(id);
  const detail = projectQuery.data;
  const candidates = detail?.candidates ?? [];
  const [selectedId, setSelectedId] = useState<string | undefined>(undefined);
  const [format, setFormat] = useState<ApiFormat>("9:16");
  const [draftTitle, setDraftTitle] = useState("");
  const [draftHeadline, setDraftHeadline] = useState("");
  const [draftCropX, setDraftCropX] = useState(0.5);
  const [cropXOverridden, setCropXOverridden] = useState(false);
  const [draftCropBias, setDraftCropBias] = useState(0);
  const [draftStart, setDraftStart] = useState("0");
  const [draftEnd, setDraftEnd] = useState("0");

  useEffect(() => {
    if (!detail) return;
    setFormat(detail.settings.default_format);
  }, [detail?.project_id]);

  useEffect(() => {
    if (!detail || !detail.candidates.length) {
      setSelectedId(undefined);
      return;
    }
    setSelectedId((current) => {
      if (current && detail.candidates.some((candidate) => candidate.id === current)) {
        return current;
      }
      return (
        detail.candidates.find((candidate) => candidate.status === "approved")?.id ??
        detail.candidates[0]?.id
      );
    });
  }, [detail?.project_id, detail?.candidates]);

  const selected = candidates.find((candidate) => candidate.id === selectedId);
  const currentIndex = selected
    ? candidates.findIndex((candidate) => candidate.id === selected.id)
    : -1;
  const renderedArtifact = selected
    ? detail?.render_artifacts.find(
        (artifact) =>
          artifact.candidate_id === selected.id && artifact.format === format && artifact.label === "MP4",
      )
    : undefined;
  const videoSrc = renderedArtifact?.url ?? detail?.source_video_url ?? undefined;

  useEffect(() => {
    if (!selected) return;
    setDraftTitle(selected.title);
    setDraftHeadline(selected.editorial_headline ?? "");
    setDraftCropX(selected.crop_x ?? 0.5);
    setCropXOverridden(selected.crop_x !== null);
    setDraftCropBias(selected.crop_vertical_bias ?? 0);
    setDraftStart(String(selected.start));
    setDraftEnd(String(selected.end));
  }, [
    selected?.id,
    selected?.title,
    selected?.editorial_headline,
    selected?.crop_x,
    selected?.crop_vertical_bias,
    selected?.start,
    selected?.end,
  ]);

  async function refresh() {
    if (!id) return;
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.project(id) }),
      queryClient.invalidateQueries({ queryKey: queryKeys.projects }),
    ]);
  }

  const approve = useMutation({
    mutationFn: (candidateId: string) => api.approveCandidate(id as string, candidateId),
    onSuccess: async () => {
      await refresh();
      toast.success("Clip approved.");
    },
    onError: (error) => toast.error(errorText(error, "Could not approve clip.")),
  });

  const reject = useMutation({
    mutationFn: (candidateId: string) => api.rejectCandidate(id as string, candidateId),
    onSuccess: async () => {
      await refresh();
      toast.success("Clip rejected.");
    },
    onError: (error) => toast.error(errorText(error, "Could not reject clip.")),
  });

  const update = useMutation({
    mutationFn: () => {
      if (!id || !selected) throw new Error("No clip selected.");
      const start = Number(draftStart);
      const end = Number(draftEnd);
      if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) {
        throw new Error("Clip end must be after its start.");
      }
      return api.updateCandidate(id, selected.id, {
        title: draftTitle.trim(),
        editorial_headline: draftHeadline.trim(),
        crop_x: cropXOverridden ? draftCropX : null,
        crop_vertical_bias: draftCropBias,
        start,
        end,
      });
    },
    onSuccess: async () => {
      await refresh();
      toast.success("Clip updated.");
    },
    onError: (error) => toast.error(errorText(error, "Could not update clip.")),
  });

  function selectOffset(offset: number) {
    const next = candidates[currentIndex + offset];
    if (next) setSelectedId(next.id);
  }

  const error = projectQuery.error instanceof Error ? projectQuery.error.message : null;

  if (!id) {
    return (
      <>
        <div className="mb-6">
          <h1 className="text-2xl font-semibold">Video editor</h1>
        </div>
        <EmptyProjects />
      </>
    );
  }

  if (projectQuery.isLoading) {
    return (
      <div className="space-y-5" role="status" aria-label="Loading editor">
        <div className="h-10 w-72 rounded bg-muted" />
        <div className="editor-layout">
          <div className="editor-preview rounded-md bg-card" />
          <div className="h-96 rounded-md bg-card" />
        </div>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="empty-state">
        <CircleAlert className="mx-auto mb-4 text-destructive" />
        <h2 className="text-base text-foreground">Could not load the editor</h2>
        <p className="mt-2">{error ?? "Project not found."}</p>
        <Button className="mt-5" onClick={() => void projectQuery.refetch()}>
          <RefreshCw />
          Retry
        </Button>
      </div>
    );
  }

  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
            <Link to="/projects">Projects</Link>
            <span>/</span>
            <span>Video editor</span>
          </div>
          <h1 className="text-2xl font-semibold">{detail.title}</h1>
        </div>
        <div className="flex items-center gap-3">
          <Status status={statusLabel(detail.status)} />
          <Button asChild>
            <Link to="/rendering" search={{ project: id }}>
              <Download />
              Export clips
            </Link>
          </Button>
        </div>
      </div>
      <div className="editor-layout">
        <div className="min-w-0">
          {videoSrc ? (
            <ClipPlayer
              src={videoSrc}
              {...(renderedArtifact ? {} : { start: selected?.start, end: selected?.end })}
              {...(detail.thumbnail_url ? { poster: detail.thumbnail_url } : {})}
              vertical={format === "9:16"}
            />
          ) : (
            <div className="relative">
              <ProjectImage image={detail.thumbnail_url ?? ""} name={detail.title} className="editor-preview" />
              <span className="absolute left-3 top-3 rounded bg-background/80 px-2 py-1 text-[10px] text-foreground">
                Source video becomes available after ingestion
              </span>
            </div>
          )}
          <div className="flex items-center justify-between py-4">
            <span className="text-xs text-muted-foreground">
              {selected
                ? `${formatDuration(selected.start)} – ${formatDuration(selected.end)}`
                : "No clip selected"}
              {renderedArtifact ? " · rendered MP4" : ""}
            </span>
            <div className="flex gap-1">
              <Button
                variant="ghost"
                size="icon"
                aria-label="Previous clip"
                title="Previous clip"
                disabled={currentIndex <= 0}
                onClick={() => selectOffset(-1)}
              >
                <SkipBack />
              </Button>
              <Button
                variant="secondary"
                size="icon"
                aria-label="Select next clip"
                title="Select next clip"
                disabled={currentIndex >= candidates.length - 1}
                onClick={() => selectOffset(1)}
              >
                <SkipForward />
              </Button>
            </div>
            <span className="text-xs text-muted-foreground">{format}</span>
          </div>
          <div className="timeline">
            <div className="mb-3 flex items-center justify-between">
              <p className="flex items-center gap-2 text-xs">
                <Film size={14} className="text-primary" />
                Selected range
              </p>
              <span className="text-[10px] text-muted-foreground">
                {candidates.length} discovered cuts
              </span>
            </div>
            <div className="timeline-track">
              <Film size={14} />
              <span className="truncate text-xs">
                {selected
                  ? `${formatDuration(selected.start)} → ${formatDuration(selected.end)} · ${formatDuration(selected.duration)}`
                  : "Select a discovered cut to preview"}
              </span>
            </div>
            <div className="mt-2 rounded border border-success/25 bg-success/10 p-3 text-xs text-success">
              <Captions size={14} className="mr-2 inline" />
              Revise título, enquadramento e legendas abaixo antes de exportar.
            </div>
          </div>
          <section className="mt-7 border-t border-border pt-5">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-medium">Clip settings</h2>
              {selected && <Status status={candidateStatusLabel(selected.status)} />}
            </div>
            {selected ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-6">
                  <div className="flex items-center gap-3">
                    <Ratio size={16} className="text-muted-foreground" />
                    <label className="text-xs" htmlFor="aspect">
                      Aspect ratio
                    </label>
                    <select
                      id="aspect"
                      className="filter-select"
                      value={format}
                      onChange={(e) => setFormat(e.target.value === "16:9" ? "16:9" : "9:16")}
                    >
                      <option value="9:16">9:16</option>
                      <option value="16:9">16:9</option>
                    </select>
                  </div>
                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Scissors size={15} />
                    Score {Math.round(selected.score)} · Hook {Math.round(selected.hook_score)}
                  </div>
                </div>
                <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_120px_120px]">
                  <label className="field">
                    <span>Clip title · {draftTitle.length}/60</span>
                    <input
                      value={draftTitle}
                      maxLength={120}
                      onChange={(e) => setDraftTitle(e.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span>Start (s)</span>
                    <input
                      type="number"
                      min="0"
                      step="0.1"
                      value={draftStart}
                      onChange={(e) => setDraftStart(e.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span>End (s)</span>
                    <input
                      type="number"
                      min="0"
                      step="0.1"
                      value={draftEnd}
                      onChange={(e) => setDraftEnd(e.target.value)}
                    />
                  </label>
                </div>
                <label className="field">
                  <span>On-screen headline · {draftHeadline.length}/60</span>
                  <input
                    value={draftHeadline}
                    maxLength={120}
                    placeholder="Texto exibido no topo do vídeo"
                    onChange={(e) => setDraftHeadline(e.target.value)}
                  />
                </label>
                <div className="grid gap-4 md:grid-cols-2">
                  <label className="field">
                    <span>
                      Crop horizontal{" "}
                      {cropXOverridden ? `${Math.round(draftCropX * 100)}%` : "(auto)"}
                    </span>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.01"
                      value={draftCropX}
                      onChange={(e) => {
                        setCropXOverridden(true);
                        setDraftCropX(Number(e.target.value));
                      }}
                    />
                  </label>
                  <label className="field">
                    <span>Margem de topo {Math.round(draftCropBias * 100)}%</span>
                    <input
                      type="range"
                      min="-0.2"
                      max="0.4"
                      step="0.01"
                      value={draftCropBias}
                      onChange={(e) => setDraftCropBias(Number(e.target.value))}
                    />
                  </label>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                  <span>Margem positiva sobe o enquadramento e protege o topo da cabeça.</span>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={!cropXOverridden}
                    onClick={() => setCropXOverridden(false)}
                  >
                    Usar crop automático
                  </Button>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="secondary"
                    onClick={() => update.mutate()}
                    disabled={update.isPending}
                  >
                    {update.isPending ? <LoaderCircle className="animate-spin" /> : <Save />}
                    Save changes
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() => approve.mutate(selected.id)}
                    disabled={approve.isPending || selected.status === "approved"}
                  >
                    <Check />
                    Approve clip
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => reject.mutate(selected.id)}
                    disabled={reject.isPending || selected.status === "rejected"}
                  >
                    <X />
                    Reject
                  </Button>
                </div>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">Select a discovered cut to edit it.</p>
            )}
          </section>
          {selected && (
            <section className="mt-7 border-t border-border pt-5">
              <h2 className="mb-3 text-sm font-medium">Legendas</h2>
              <SubtitleEditor projectId={id} candidateId={selected.id} />
            </section>
          )}
        </div>
        <aside className="border-l border-border pl-5 max-[760px]:mt-7 max-[760px]:border-l-0 max-[760px]:pl-0">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="text-sm font-medium">Discovered cuts</h2>
            <span className="rounded bg-primary/10 px-2 py-1 text-xs text-primary">
              {candidates.length}
            </span>
          </div>
          <div className="max-h-[580px] space-y-3 overflow-auto">
            {candidates.map((candidate, index) => (
              <div
                key={candidate.id}
                className={`border p-2.5 ${selected?.id === candidate.id ? "border-primary bg-primary/5" : "border-border bg-card"}`}
              >
                <button
                  type="button"
                  className="flex w-full items-start gap-3 text-left"
                  onClick={() => setSelectedId(candidate.id)}
                >
                  <ProjectImage
                    image={detail.thumbnail_url ?? ""}
                    name={detail.title}
                    className="h-12 w-16 shrink-0 rounded object-cover"
                  />
                  <div className="min-w-0">
                    <p className="truncate text-xs">
                      {String(index + 1).padStart(2, "0")} · {candidate.title || "Untitled cut"}
                    </p>
                    <p className="mt-2 text-[10px] text-muted-foreground">
                      {formatDuration(candidate.start)} – {formatDuration(candidate.end)} ·{" "}
                      {formatDuration(candidate.duration)}
                    </p>
                    <p className="mt-1 text-[10px] text-muted-foreground">
                      Score {Math.round(candidate.score)} · {candidateStatusLabel(candidate.status)}
                    </p>
                  </div>
                  {selected?.id === candidate.id && <Check className="ml-auto shrink-0 text-primary" />}
                </button>
                <div className="mt-2 flex gap-1 border-t border-border pt-2">
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-7 px-2 text-[10px]"
                    onClick={() => approve.mutate(candidate.id)}
                    disabled={approve.isPending || candidate.status === "approved"}
                  >
                    <Check />
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-7 px-2 text-[10px]"
                    onClick={() => reject.mutate(candidate.id)}
                    disabled={reject.isPending || candidate.status === "rejected"}
                  >
                    <X />
                    Reject
                  </Button>
                </div>
              </div>
            ))}
            {!candidates.length && (
              <div className="py-12 text-center text-xs leading-relaxed text-muted-foreground">
                <Scissors className="mx-auto mb-4" size={25} />
                No cuts have been discovered yet.
                <Button asChild variant="link" className="mt-4 text-xs">
                  <Link to="/analysis" search={{ project: id }}>
                    View analysis
                    <ArrowRight />
                  </Link>
                </Button>
              </div>
            )}
          </div>
        </aside>
      </div>
    </>
  );
}
