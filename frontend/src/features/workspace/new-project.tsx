import { useRef, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import { UploadCloud, FileVideo, FolderOpen, Link2, ArrowRight, HardDrive } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { useWorkspace } from "./store";
import { getDesktopBridge } from "./local-bridge";
import { validateSource } from "./model";
import { PageHeading } from "./shared";
export function NewProject() {
  const { addProject, settings } = useWorkspace();
  const navigate = useNavigate();
  const fileInput = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState("file");
  const [name, setName] = useState("");
  const [source, setSource] = useState("");
  const [output, setOutput] = useState(settings.outputDirectory);
  const [crop, setCrop] = useState(settings.autoCrop);
  const [subtitles, setSubtitles] = useState(settings.subtitles);
  const [language, setLanguage] = useState(settings.language);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  function selectFile(file: File | undefined) {
    if (!file) return;
    const invalid = validateSource(file.name, false);
    if (invalid) {
      setError(invalid);
      return;
    }
    setSource(file.name);
    setError("");
    if (!name) setName(file.name.replace(/\.[^.]+$/, ""));
  }
  async function chooseFile() {
    const bridge = getDesktopBridge();
    if (bridge) {
      try {
        const path = await bridge.selectVideo();
        if (path) {
          setSource(path);
          if (!name)
            setName(
              path
                .split(/[\\/]/)
                .at(-1)
                ?.replace(/\.[^.]+$/, "") ?? "",
            );
        }
      } catch {
        setError("The native file picker could not be opened.");
      }
    } else fileInput.current?.click();
  }
  async function chooseDirectory() {
    const bridge = getDesktopBridge();
    if (bridge) {
      try {
        const path = await bridge.selectDirectory();
        if (path) setOutput(path);
      } catch {
        toast.error("Could not select an output folder");
      }
    } else
      toast.info(
        "Enter an output path below. Native folder selection is available in the Windows app.",
      );
  }
  async function create() {
    const invalid = validateSource(source, mode === "url");
    if (invalid) {
      setError(invalid);
      return;
    }
    if (!name.trim()) {
      setError("Enter a project name.");
      return;
    }
    if (!output.trim()) {
      setError("Enter an output directory.");
      return;
    }
    setBusy(true);
    const id = crypto.randomUUID();
    addProject({
      id,
      name: name.trim(),
      image: "",
      source,
      created: new Date().toISOString().slice(0, 10),
      duration: "—",
      cuts: 0,
      status: "Draft",
      demo: false,
      options: { outputDirectory: output, language, autoCrop: crop, subtitles },
    });
    const bridge = getDesktopBridge();
    if (bridge) {
      try {
        await bridge.analyze({
          projectId: id,
          source,
          options: { outputDirectory: output, language, autoCrop: crop, subtitles },
        });
      } catch {
        toast.error("Project saved, but the Python engine could not start analysis.");
      }
    } else toast.success("Project created locally. Connect the Python engine to start analysis.");
    navigate({ to: "/analysis", search: { project: id } });
  }
  return (
    <>
      <PageHeading
        title="New project"
        description="Bring your video. We'll make room for your next story."
        action={false}
      />
      <div className="form-grid grid max-w-5xl grid-cols-[minmax(0,1fr)_280px] gap-10">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            create();
          }}
        >
          <h2 className="mb-4 text-base font-medium">Source video</h2>
          <div className="mb-5 flex gap-2">
            <Button
              type="button"
              variant={mode === "file" ? "secondary" : "ghost"}
              onClick={() => {
                setMode("file");
                setSource("");
              }}
            >
              <FileVideo />
              Local file
            </Button>
            <Button
              type="button"
              variant={mode === "url" ? "secondary" : "ghost"}
              onClick={() => {
                setMode("url");
                setSource("");
              }}
            >
              <Link2 />
              Video URL
            </Button>
          </div>
          {mode === "file" ? (
            <div
              className="drop-zone mb-7"
              data-dragging={dragging}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                selectFile(e.dataTransfer.files[0]);
              }}
            >
              <UploadCloud className="mx-auto mb-4 text-primary" size={34} />
              <h3 className="text-sm font-medium">{source || "Drop your video here"}</h3>
              <p className="mb-5 mt-2 text-xs text-muted-foreground">
                {source ? "Selected locally · never uploaded" : "MP4, MOV, MKV, WebM or AVI"}
              </p>
              <Button type="button" variant="outline" onClick={chooseFile}>
                <FolderOpen />
                {source ? "Change video" : "Browse files"}
              </Button>
              <input
                ref={fileInput}
                type="file"
                accept=".mp4,.mov,.mkv,.webm,.avi"
                className="hidden"
                aria-label="Video file"
                onChange={(e) => selectFile(e.target.files?.[0])}
              />
            </div>
          ) : (
            <div className="field">
              <label htmlFor="video-url">Video URL</label>
              <input
                id="video-url"
                type="url"
                placeholder="https://www.youtube.com/watch?v=..."
                value={source}
                onChange={(e) => setSource(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                The local engine will retrieve the video when connected.
              </p>
            </div>
          )}
          <div className="field">
            <label htmlFor="project-name">Project name</label>
            <input
              id="project-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Give your project a name"
            />
          </div>
          <div className="field">
            <label htmlFor="output-path">Output directory</label>
            <div className="flex gap-2">
              <input
                id="output-path"
                className="min-w-0 flex-1"
                value={output}
                onChange={(e) => setOutput(e.target.value)}
              />
              <Button
                type="button"
                variant="outline"
                size="icon"
                aria-label="Choose output directory"
                onClick={chooseDirectory}
              >
                <FolderOpen />
              </Button>
            </div>
          </div>
          {error && (
            <p
              role="alert"
              className="mb-5 rounded border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive"
            >
              {error}
            </p>
          )}
          <div className="mt-8 flex justify-end gap-3 border-t border-border pt-6">
            <Button type="button" variant="ghost" onClick={() => navigate({ to: "/projects" })}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? "Creating..." : "Create project"}
              <ArrowRight />
            </Button>
          </div>
        </form>
        <aside>
          <h2 className="mb-6 text-base font-medium">Initial settings</h2>
          <div className="field">
            <label htmlFor="language">Video language</label>
            <select id="language" value={language} onChange={(e) => setLanguage(e.target.value)}>
              {["Auto-detect", "Portuguese", "English", "Spanish"].map((l) => (
                <option key={l}>{l}</option>
              ))}
            </select>
          </div>
          <div className="flex items-center justify-between border-t border-border py-5">
            <div>
              <p className="text-sm">Auto-crop</p>
              <p className="mt-1 text-xs text-muted-foreground">Keep the speaker in frame</p>
            </div>
            <Switch checked={crop} onCheckedChange={setCrop} aria-label="Auto-crop" />
          </div>
          <div className="flex items-center justify-between border-t border-border py-5">
            <div>
              <p className="text-sm">Generate subtitles</p>
              <p className="mt-1 text-xs text-muted-foreground">Captions for every clip</p>
            </div>
            <Switch
              checked={subtitles}
              onCheckedChange={setSubtitles}
              aria-label="Generate subtitles"
            />
          </div>
          <div className="mt-8 border-t border-border pt-5 text-xs leading-relaxed text-muted-foreground">
            <HardDrive size={20} className="mb-3 text-primary" />
            Your videos stay on your computer. No accounts. No cloud uploads.
          </div>
        </aside>
      </div>
    </>
  );
}
