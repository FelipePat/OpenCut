export type ApiFormat = "9:16" | "16:9";

export type ApiProjectStatus =
  | "created"
  | "ingested"
  | "transcribed"
  | "analyzed"
  | "reviewed"
  | "rendered"
  | "failed";

export type ApiCandidateStatus = "suggested" | "approved" | "rejected" | "rendered";

export type ApiJobStatus = "queued" | "running" | "done" | "failed" | "cancelled";

export interface ApiSource {
  input_type: "youtube_url" | "local_file";
  origin: string;
  video_id: string | null;
  local_video_path: string | null;
  title: string | null;
  channel: string | null;
  duration_s: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
}

export interface ApiProjectSettings {
  default_format: ApiFormat;
  optional_formats: ApiFormat[];
  whisper_model: string;
  whisper_device: string;
  whisper_compute_type: string;
  gemini_model: string;
  language: string;
  max_candidates: number;
  min_clip_s: number;
  max_clip_s: number;
  jump_cut_enabled: boolean;
  jump_cut_silence_s: number;
  jump_cut_padding_s: number;
  auto_crop_enabled: boolean;
  crop_mode: string;
  crop_sample_fps: number;
  crop_smooth_window: number;
  subtitle_style: string;
  subtitle_words_per_line: number;
  compilation_enabled: boolean;
  compilation_strategy: string;
  compilation_transition: string;
  compilation_transition_s: number;
  audio_normalize_enabled: boolean;
  audio_target_lufs: number;
  audio_true_peak: number;
  audio_lra: number;
  rights_license: string;
  rights_attribution: string;
  rights_channel: string;
  rights_auto_credit: boolean;
  source_radar_enabled: boolean;
  peak_frame_enabled: boolean;
  peak_frame_search_s: number;
  peak_frame_sample_fps: number;
  compliance_enabled: boolean;
  compliance_strict: boolean;
  compliance_min_duration_s: number;
  compliance_min_short_side: number;
  compliance_lufs_tolerance: number;
  compliance_end_card_s: number;
}

export interface ApiCandidate {
  id: string;
  start: number;
  end: number;
  duration: number;
  score: number;
  hook_score: number;
  retention_score: number;
  clarity_score: number;
  hook_text: string;
  reason: string;
  title: string;
  editorial_headline: string;
  description: string;
  hashtags: string[];
  status: ApiCandidateStatus;
  source_signals: string[];
  editing_notes: string[];
  crop_x: number | null;
  crop_vertical_bias: number;
  subtitle_overrides: ApiSubtitleOverride[];
}

export interface ApiSubtitleOverride {
  source_start: number;
  text: string;
}

export interface ApiSubtitleCue {
  index: number;
  source_start: number;
  start: number;
  end: number;
  text: string;
  override: string | null;
  edited_text: string;
}

export interface ApiSubtitlePreview {
  candidate_id: string;
  words_per_line: number;
  cues: ApiSubtitleCue[];
}

export interface ApiRender {
  candidate_id: string;
  format: ApiFormat;
  status: "pending" | "running" | "done" | "failed";
  render_kind: string;
  candidate_ids: string[];
  order: string[];
  transition: string | null;
  video_path: string | null;
  ass_path: string | null;
  srt_path: string | null;
  metadata_json_path: string | null;
  metadata_txt_path: string | null;
  thumbnail_path: string | null;
  ffmpeg_log_path: string | null;
  jump_cut_applied: boolean;
  auto_crop_applied: boolean;
  audio_normalized: boolean;
  provenance_digest: string | null;
  error: string | null;
}

export interface ApiArtifact {
  candidate_id: string;
  format: ApiFormat;
  label: string;
  path: string;
  url: string;
}

export interface ApiJob {
  id: string;
  project_id: string;
  kind: "ingest" | "run" | "transcribe" | "analyze" | "render";
  status: ApiJobStatus;
  stage: string;
  progress: number;
  message: string;
  logs: string[];
  log_path?: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApiRightsFlag {
  candidate_id: string;
  reason: string;
  severity: string;
  evidence: string;
}

export interface ApiRightsReport {
  schema_version: string;
  project_id: string;
  checked_at: string;
  flags: ApiRightsFlag[];
  auto_credit_applied: boolean;
  attribution: string;
  license: string;
  note: string;
}

export interface ApiRightsResponse {
  summary: string;
  report: ApiRightsReport;
  artifact: string | null;
  artifact_url?: string | null;
}

export interface ApiPipelineError {
  stage: string;
  message: string;
  detail: string | null;
  created_at: string;
}

export interface ApiLog {
  project_id: string;
  name: string;
  size: number;
  mtime: number;
  url: string;
}

export interface ApiProjectSummary {
  project_id: string;
  title: string;
  status: ApiProjectStatus;
  created_at: string;
  updated_at: string;
  duration_s: number | null;
  candidate_count: number;
  approved_candidate_count: number;
  render_count: number;
  thumbnail_url: string | null;
  source: ApiSource;
  settings: Pick<
    ApiProjectSettings,
    "default_format" | "language" | "auto_crop_enabled" | "jump_cut_enabled"
  >;
}

export interface ApiProjectDetail extends Omit<ApiProjectSummary, "candidate_count"> {
  workspace_dir: string;
  /** LLM ativo na curadoria: 'gemini' | 'ollama'/'lmstudio' (local) | 'fallback'. */
  analysis?: { provider?: string | null } | null;
  source_video_url: string | null;
  transcript_available: boolean;
  transcript_word_count: number;
  candidates: ApiCandidate[];
  renders: ApiRender[];
  render_artifacts: ApiArtifact[];
  settings: ApiProjectSettings;
  jobs: ApiJob[];
  errors: ApiPipelineError[];
  compilation_order: string[];
}

export interface ApiConfig {
  workspaces_dir: string;
  templates_dir: string;
  default_format: ApiFormat;
  language: string;
  llm_provider: string;
  prescore_enabled: boolean;
  audio_normalize_enabled: boolean;
  compliance_enabled: boolean;
}

export interface ApiHealthComponent {
  ok: boolean;
  detail: string;
  critical: boolean;
}

export interface ApiHealth {
  ok: boolean;
  components?: Record<string, ApiHealthComponent>;
}

export interface CreateProjectInput {
  mode: "url" | "file";
  url?: string;
  file?: File;
  title?: string;
  format: ApiFormat;
  language?: string;
  autoCrop?: boolean;
  jumpCut?: boolean;
}

export interface CreateProjectResult {
  project: ApiProjectDetail;
  job_id: string;
  status: ApiJobStatus;
}

export interface JobStart {
  job_id: string;
  status: ApiJobStatus;
}

export interface RunOptions {
  approve_all?: boolean;
  skip_render?: boolean;
  force?: boolean;
  format?: ApiFormat;
  no_jump_cut?: boolean;
  no_auto_crop?: boolean;
  loudnorm?: boolean;
}

export interface RenderOptions {
  candidate_ids?: string[];
  format?: ApiFormat;
  force?: boolean;
  no_jump_cut?: boolean;
  no_auto_crop?: boolean;
  compile?: boolean;
  order?: string[];
  transition?: "cut" | "fade";
  transition_s?: number;
  loudnorm?: boolean;
  target_lufs?: number;
}

export interface CandidatePatch {
  start?: number;
  end?: number;
  title?: string;
  editorial_headline?: string;
  description?: string;
  hook_text?: string;
  hashtags?: string[];
  crop_x?: number | null;
  crop_vertical_bias?: number;
  subtitle_overrides?: ApiSubtitleOverride[];
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function errorMessage(response: Response): Promise<string> {
  const contentType = response.headers.get("content-type") ?? "";
  try {
    if (contentType.includes("application/json")) {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") return body.detail;
      if (body.detail) return JSON.stringify(body.detail);
    }
    const text = await response.text();
    if (text.trim()) return text.trim();
  } catch {
    // Fall through to the generic message.
  }
  return `Request failed with status ${response.status}.`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError(
      0,
      "Could not reach the local OpenCut engine. Start it with `opencut ui` and try again.",
    );
  }
  if (!response.ok) {
    throw new ApiError(response.status, await errorMessage(response));
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

function jsonRequest(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export const api = {
  health: () => request<ApiHealth>("/health"),
  listLogs: () => request<{ logs: ApiLog[] }>("/logs"),
  getLog: (projectId: string, name: string) =>
    request<{ project_id: string; name: string; truncated: boolean; text: string }>(
      `/logs/${encodeURIComponent(projectId)}/${encodeURIComponent(name)}`,
    ),

  config: () => request<ApiConfig>("/config"),

  listProjects: async () =>
    (await request<{ projects: ApiProjectSummary[] }>("/projects")).projects,

  getProject: (projectId: string) =>
    request<ApiProjectDetail>(`/projects/${encodeURIComponent(projectId)}`),

  createProject: async (input: CreateProjectInput): Promise<CreateProjectResult> => {
    const form = new FormData();
    if (input.mode === "url") {
      form.append("url", input.url ?? "");
    } else if (input.file) {
      form.append("file", input.file, input.file.name);
    }
    if (input.title?.trim()) {
      form.append("title_hint", input.title.trim());
    }
    form.append("format", input.format);
    if (input.language) form.append("language", input.language);
    if (input.autoCrop !== undefined) form.append("auto_crop", String(input.autoCrop));
    if (input.jumpCut !== undefined) form.append("jump_cut", String(input.jumpCut));
    return request<CreateProjectResult>("/projects", { method: "POST", body: form });
  },

  runPipeline: (projectId: string, options: RunOptions = {}) =>
    request<JobStart>(
      `/projects/${encodeURIComponent(projectId)}/run`,
      jsonRequest("POST", options),
    ),

  transcribeProject: (projectId: string, force = false) =>
    request<JobStart>(
      `/projects/${encodeURIComponent(projectId)}/transcribe`,
      jsonRequest("POST", { force }),
    ),

  analyzeProject: (projectId: string, force = false) =>
    request<JobStart>(
      `/projects/${encodeURIComponent(projectId)}/analyze`,
      jsonRequest("POST", { force }),
    ),

  approveCandidate: (projectId: string, candidateId: string) =>
    request<{ ok: boolean; candidate_id: string; status: ApiCandidateStatus }>(
      `/projects/${encodeURIComponent(projectId)}/candidates/${encodeURIComponent(candidateId)}/approve`,
      { method: "POST" },
    ),

  rejectCandidate: (projectId: string, candidateId: string) =>
    request<{ ok: boolean; candidate_id: string; status: ApiCandidateStatus }>(
      `/projects/${encodeURIComponent(projectId)}/candidates/${encodeURIComponent(candidateId)}/reject`,
      { method: "POST" },
    ),

  updateCandidate: (projectId: string, candidateId: string, patch: CandidatePatch) =>
    request<{ ok: boolean; candidate_id: string; start: number; end: number }>(
      `/projects/${encodeURIComponent(projectId)}/candidates/${encodeURIComponent(candidateId)}/update`,
      jsonRequest("POST", patch),
    ),

  getCandidateSubtitles: (projectId: string, candidateId: string) =>
    request<ApiSubtitlePreview>(
      `/projects/${encodeURIComponent(projectId)}/candidates/${encodeURIComponent(candidateId)}/subtitles`,
    ),

  updateCandidateSubtitles: (
    projectId: string,
    candidateId: string,
    overrides: ApiSubtitleOverride[],
  ) =>
    request<ApiSubtitlePreview>(
      `/projects/${encodeURIComponent(projectId)}/candidates/${encodeURIComponent(candidateId)}/subtitles`,
      jsonRequest("POST", { overrides }),
    ),

  renderProject: (projectId: string, options: RenderOptions = {}) =>
    request<JobStart>(
      `/projects/${encodeURIComponent(projectId)}/render`,
      jsonRequest("POST", options),
    ),

  cancelJob: (jobId: string) =>
    request<{ job_id: string; status: string; ok: boolean }>(
      `/jobs/${encodeURIComponent(jobId)}/cancel`,
      jsonRequest("POST", {}),
    ),

  shutdownServer: () =>
    request<{ ok: boolean; message: string }>("/shutdown", jsonRequest("POST", {})),

  updateSettings: (projectId: string, patch: Partial<ApiProjectSettings>) =>
    request<{ ok: boolean; project: ApiProjectDetail }>(
      `/projects/${encodeURIComponent(projectId)}/settings`,
      jsonRequest("PATCH", patch),
    ),

  rightsReport: (projectId: string, force = false) => {
    const query = force ? "?force=true" : "";
    return request<ApiRightsResponse>(
      `/projects/${encodeURIComponent(projectId)}/rights${query}`,
    );
  },

  deleteProject: (projectId: string) =>
    request<{ ok: boolean; project_id: string }>(
      `/projects/${encodeURIComponent(projectId)}`,
      { method: "DELETE" },
    ),

  listJobs: async (projectId?: string) => {
    const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    return (await request<{ jobs: ApiJob[] }>(`/jobs${query}`)).jobs;
  },

  getJob: (jobId: string) => request<ApiJob>(`/jobs/${encodeURIComponent(jobId)}`),
};
