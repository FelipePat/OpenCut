import type { ApiJobStatus, ApiProjectSummary } from "./api";

export type ProjectStatus = "Ready" | "Analyzing" | "Draft" | "Failed";
export interface AnalysisOptions {
  language: string;
  autoCrop: boolean;
}
export interface Project {
  id: string;
  name: string;
  image: string;
  source: string;
  created: string;
  duration: string;
  cuts: number;
  status: ProjectStatus;
  options?: AnalysisOptions;
}

export function statusLabel(status: string): ProjectStatus {
  switch (status) {
    case "failed":
      return "Failed";
    case "created":
      return "Draft";
    case "ingested":
    case "transcribed":
      return "Analyzing";
    default:
      return "Ready";
  }
}

export function jobStatusLabel(status: ApiJobStatus): string {
  switch (status) {
    case "queued":
      return "Queued";
    case "running":
      return "Running";
    case "failed":
      return "Failed";
    default:
      return "Completed";
  }
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || seconds <= 0) return "—";
  const total = Math.round(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const remaining = total % 60;
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(remaining).padStart(2, "0")}`;
  }
  return `${minutes}:${String(remaining).padStart(2, "0")}`;
}

export function formatDate(iso: string): string {
  return iso.slice(0, 10);
}

export function mapProjectSummary(project: ApiProjectSummary): Project {
  return {
    id: project.project_id,
    name: project.title || project.project_id,
    image: project.thumbnail_url ?? "",
    source: project.source.title || project.source.origin,
    created: formatDate(project.created_at),
    duration: formatDuration(project.duration_s),
    cuts: project.candidate_count,
    status: statusLabel(project.status),
    options: {
      language: project.settings.language,
      autoCrop: project.settings.auto_crop_enabled,
    },
  };
}

export function filterProjects(projects: Project[], query: string, status: string, sort: string) {
  return projects
    .filter(
      (p) =>
        p.name.toLowerCase().includes(query.toLowerCase()) &&
        (status === "All statuses" || p.status === status),
    )
    .sort((a, b) =>
      sort === "Name" ? a.name.localeCompare(b.name) : b.created.localeCompare(a.created),
    );
}

export function validateSource(source: string, isUrl: boolean): string | null {
  if (!source.trim()) return "Select a video or enter a video URL.";
  if (isUrl) {
    try {
      const url = new URL(source);
      if (!["https:", "http:"].includes(url.protocol))
        return "Use a valid HTTP or HTTPS video URL.";
    } catch {
      return "Use a valid HTTP or HTTPS video URL.";
    }
  } else if (!/\.(mp4|mov|mkv|webm|avi)$/i.test(source))
    return "Choose an MP4, MOV, MKV, WebM or AVI video.";
  return null;
}

export const analysisSteps = [
  "Importing video",
  "Transcribing audio",
  "AI analysis",
  "Review & edit",
  "Ready to render",
];

export const languageOptions = [
  { value: "auto", label: "Auto-detect" },
  { value: "pt", label: "Portuguese" },
  { value: "en", label: "English" },
  { value: "es", label: "Spanish" },
];
