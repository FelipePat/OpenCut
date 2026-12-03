import { useRef, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { UploadCloud, FileVideo, Link2, ArrowRight, HardDrive, LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { api, type ApiFormat } from "./api";
import { useWorkspace } from "./store";
import { languageOptions, validateSource } from "./model";
import { PageHeading } from "./shared";
import { queryKeys } from "./queries";

export function NewProject() {
  const { settings } = useWorkspace();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<"file" | "url">("file");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [format, setFormat] = useState<ApiFormat>("9:16");
  const [language, setLanguage] = useState(settings.language);
  const [autoCrop, setAutoCrop] = useState(settings.autoCrop);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function pickFile(next: File | null) {
    if (!next) return;
    const invalid = validateSource(next.name, false);
    if (invalid) {
      setError(invalid);
      return;
    }
    setFile(next);
    setError("");
    if (!name) setName(next.name.replace(/\.[^.]+$/, ""));
  }

  async function create() {
    const invalid = mode === "url" ? validateSource(url, true) : file ? null : "Choose a video file.";
    if (invalid) {
      setError(invalid);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const created = await api.createProject({
        mode,
        ...(mode === "url" ? { url: url.trim() } : {}),
        ...(mode === "file" && file ? { file } : {}),
        ...(name.trim() ? { title: name.trim() } : {}),
        format,
        language,
        autoCrop,
      });
      const projectId = created.project.project_id;
      await queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      toast.success("Project created. Starting the local pipeline.");
      try {
        await api.runPipeline(projectId, {
          approve_all: false,
          skip_render: true,
          format,
        });
      } catch (runError) {
        toast.error(
          runError instanceof Error
            ? `Project created, but analysis could not start: ${runError.message}`
            : "Project created, but analysis could not start.",
        );
      }
      navigate({ to: "/analysis", search: { project: projectId } });
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : "Could not create project.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeading
        title="New project"
        description="Bring in a video and let the local engine find the moments worth keeping."
        action={false}
      />
      <div className="form-grid grid grid-cols-[minmax(0,1fr)_320px] gap-8">
        <div className="space-y-6">
          <section className="panel">
            <h2 className="mb-1 text-sm font-medium">Video source</h2>
            <p className="mb-5 text-xs text-muted-foreground">
              Files are uploaded to your local OpenCut server only. Nothing leaves this machine.
            </p>
            <div className="mb-5 flex gap-2">
              <button
                type="button"
                className={`source-tab ${mode === "file" ? "active" : ""}`}
                onClick={() => setMode("file")}
              >
                <FileVideo size={15} />
                Local file
              </button>
              <button
                type="button"
                className={`source-tab ${mode === "url" ? "active" : ""}`}
                onClick={() => setMode("url")}
              >
                <Link2 size={15} />
                Video URL
              </button>
            </div>
            {mode === "file" ? (
              <div
                className={`upload-zone ${dragging ? "border-primary" : ""}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragging(true);
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragging(false);
                  pickFile(e.dataTransfer.files[0] ?? null);
                }}
              >
                <UploadCloud size={28} className="text-primary" />
                <p className="mt-3 text-sm font-medium">
                  {file ? file.name : "Drop a video here or browse"}
                </p>
                <p className="mt-1 text-xs text-muted-foreground">MP4, MOV, MKV, WebM or AVI</p>
                <input
                  ref={fileInput}
                  type="file"
                  accept="video/*,.mkv"
                  className="hidden"
                  onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
                />
                <Button
                  type="button"
                  variant="outline"
                  className="mt-4"
                  onClick={() => fileInput.current?.click()}
                >
                  Choose file
                </Button>
              </div>
            ) : (
              <label className="field">
                <span>Video URL</span>
                <input
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                  type="url"
                />
                <small>YouTube, Vimeo and other sources supported by yt-dlp.</small>
              </label>
            )}
          </section>
          <section className="panel">
            <h2 className="mb-1 text-sm font-medium">Project details</h2>
            <p className="mb-5 text-xs text-muted-foreground">
              The engine uses the source title when this field is empty.
            </p>
            <label className="field">
              <span>Project name</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Optional"
              />
            </label>
          </section>
        </div>
        <aside className="space-y-5">
          <section className="panel">
            <h2 className="mb-4 text-sm font-medium">Output</h2>
            <label className="field">
              <span>Primary format</span>
              <select
                value={format}
                onChange={(e) => setFormat(e.target.value === "16:9" ? "16:9" : "9:16")}
              >
                <option value="9:16">9:16 · Shorts</option>
                <option value="16:9">16:9 · Long-form</option>
              </select>
            </label>
            <label className="field mt-4">
              <span>Language</span>
              <select value={language} onChange={(e) => setLanguage(e.target.value)}>
                {languageOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <div className="mt-5 flex items-center justify-between gap-4">
              <div>
                <p className="text-xs font-medium">Auto-crop</p>
                <p className="mt-1 text-[10px] text-muted-foreground">
                  Track faces for vertical framing.
                </p>
              </div>
              <Switch checked={autoCrop} onCheckedChange={setAutoCrop} />
            </div>
            <div className="mt-5 rounded-md border border-border p-3 text-[10px] leading-relaxed text-muted-foreground">
              <HardDrive size={13} className="mb-1.5 text-primary" />
              Outputs are written inside the project workspace under{" "}
              <code>workspaces/&lt;project&gt;/exports</code>. Subtitles are generated automatically
              by the engine.
            </div>
          </section>
          {error && (
            <p className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {error}
            </p>
          )}
          <Button className="w-full" onClick={() => void create()} disabled={busy}>
            {busy ? <LoaderCircle className="animate-spin" /> : <ArrowRight />}
            {busy ? "Starting pipeline..." : "Create & analyze"}
          </Button>
          <p className="text-center text-[10px] text-muted-foreground">
            Processing runs locally through the OpenCut Python engine.
          </p>
        </aside>
      </div>
    </>
  );
}
