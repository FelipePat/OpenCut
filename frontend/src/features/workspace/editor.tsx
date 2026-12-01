import { Link } from "@tanstack/react-router";
import { useState } from "react";
import {
  Play,
  Pause,
  SkipBack,
  SkipForward,
  Volume2,
  Scissors,
  Download,
  Maximize,
  Film,
  ArrowRight,
  Captions,
  Ratio,
  Check,
  Settings2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Slider } from "@/components/ui/slider";
import { toast } from "sonner";
import { useWorkspace } from "./store";
import { PageHeading, EmptyProjects, Status } from "./shared";
import { ProjectImage } from "./project-image";
export function Editor({ projectId }: { projectId?: string }) {
  const { projects } = useWorkspace();
  const project = projects.find((p) => p.id === projectId) ?? projects[0];
  const [clip, setClip] = useState(0);
  const [aspect, setAspect] = useState("16:9");
  const [captions, setCaptions] = useState(project?.options?.subtitles ?? true);
  const [position, setPosition] = useState([0]);
  if (!project)
    return (
      <>
        <PageHeading title="Video editor" description="Your creative workspace." action={false} />
        <EmptyProjects />
      </>
    );
  const count = project.cuts;
  const clips = Array.from({ length: count }, (_, i) => ({
    title:
      ["The journey begins", "A different perspective", "The perfect moment", "Into the unknown"][
        i % 4
      ] ?? "Highlight",
    time: `00:${String(12 + i * 14).padStart(2, "0")}`,
    duration: `${24 + (i % 8)}s`,
  }));
  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
            <Link to="/projects">Projects</Link>
            <span>/</span>
            <span>Video editor</span>
          </div>
          <h1 className="text-2xl font-semibold">{project.name}</h1>
        </div>
        <div className="flex items-center gap-3">
          <Status status={project.status} />
          <Button asChild>
            <Link to="/rendering" search={{ project: project.id }}>
              <Download />
              Export clips
            </Link>
          </Button>
        </div>
      </div>
      <div className="editor-layout">
        <div className="min-w-0">
          <div className="relative">
            <ProjectImage image={project.image} name={project.name} className="editor-preview" />
            {project.demo && (
              <span className="absolute left-3 top-3 rounded bg-background/80 px-2 py-1 text-[10px] text-foreground">
                Demo still · engine offline
              </span>
            )}
            {captions && project.demo && (
              <span className="absolute bottom-7 left-1/2 w-max max-w-[90%] -translate-x-1/2 rounded bg-background/80 px-3 py-2 text-center text-sm font-medium">
                Every great story starts with a moment.
              </span>
            )}
          </div>
          <div className="flex items-center justify-between py-4">
            <span className="text-xs text-muted-foreground">00:00 / {project.duration}</span>
            <div className="flex gap-1">
              <Button
                variant="ghost"
                size="icon"
                aria-label="Previous clip"
                title="Previous clip"
                disabled={!count}
                onClick={() => setClip(Math.max(0, clip - 1))}
              >
                <SkipBack />
              </Button>
              <Button
                variant="secondary"
                size="icon"
                aria-label="Play preview"
                title="Play preview"
                onClick={() =>
                  toast.info(
                    "Video playback becomes available with the local engine. This preview shows a project still.",
                  )
                }
              >
                <Play />
              </Button>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Next clip"
                title="Next clip"
                disabled={!count}
                onClick={() => setClip(Math.min(count - 1, clip + 1))}
              >
                <SkipForward />
              </Button>
            </div>
            <span className="text-xs text-muted-foreground">{aspect}</span>
          </div>
          <div className="timeline">
            <div className="mb-3 flex items-center justify-between">
              <p className="flex items-center gap-2 text-xs">
                <Film size={14} className="text-primary" />
                Video timeline
              </p>
              <span className="text-[10px] text-muted-foreground">
                {project.demo ? "Demo sequence" : "No analyzed clips"}
              </span>
            </div>
            <Slider
              value={position}
              onValueChange={setPosition}
              max={100}
              step={1}
              aria-label="Timeline position"
            />
            <div className="mt-3 flex justify-between text-[10px] text-muted-foreground">
              <span>00:00</span>
              <span>00:15</span>
              <span>00:30</span>
              <span>00:45</span>
              <span>01:00</span>
            </div>
            <div className="timeline-track">
              <Film size={14} />
              <span className="truncate text-xs">{project.source}</span>
            </div>
            {captions && (
              <div className="mt-2 rounded border border-success/25 bg-success/10 p-3 text-xs text-success">
                <Captions size={14} className="mr-2 inline" />
                {project.demo
                  ? "Every great story starts with a moment."
                  : "Subtitles pending transcription"}
              </div>
            )}
          </div>
          <section className="mt-7 border-t border-border pt-5">
            <h2 className="mb-5 text-sm font-medium">Clip settings</h2>
            <div className="flex flex-wrap items-center gap-6">
              <div className="flex items-center gap-3">
                <Ratio size={16} className="text-muted-foreground" />
                <label className="text-xs" htmlFor="aspect">
                  Aspect ratio
                </label>
                <select
                  id="aspect"
                  className="filter-select"
                  value={aspect}
                  onChange={(e) => setAspect(e.target.value)}
                >
                  <option>16:9</option>
                  <option>9:16</option>
                  <option>1:1</option>
                </select>
              </div>
              <div className="flex items-center gap-3">
                <Captions size={16} className="text-muted-foreground" />
                <span className="text-xs">Subtitles</span>
                <Switch
                  aria-label="Editor subtitles"
                  checked={captions}
                  onCheckedChange={setCaptions}
                />
              </div>
            </div>
          </section>
        </div>
        <aside className="border-l border-border pl-5 max-[760px]:mt-7 max-[760px]:border-l-0 max-[760px]:pl-0">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="text-sm font-medium">Discovered cuts</h2>
            <span className="rounded bg-primary/10 px-2 py-1 text-xs text-primary">{count}</span>
          </div>
          <div className="max-h-[580px] space-y-3 overflow-auto">
            {clips.map((c, i) => (
              <Button
                key={i}
                variant="ghost"
                onClick={() => setClip(i)}
                className={`h-auto w-full justify-start whitespace-normal border p-2.5 text-left ${clip === i ? "border-primary bg-primary/5" : "border-border bg-card"}`}
              >
                <ProjectImage
                  image={project.image}
                  name={project.name}
                  className="h-12 w-16 shrink-0 rounded object-cover"
                />
                <div className="min-w-0">
                  <p className="truncate text-xs">
                    {String(i + 1).padStart(2, "0")} · {c.title}
                  </p>
                  <p className="mt-2 text-[10px] text-muted-foreground">
                    {c.time} · {c.duration}
                  </p>
                </div>
                {clip === i && <Check className="ml-auto shrink-0 text-primary" />}
              </Button>
            ))}
            {!count && (
              <div className="py-12 text-center text-xs leading-relaxed text-muted-foreground">
                <Scissors className="mx-auto mb-4" size={25} />
                Run video analysis to discover clips.
                <Button asChild variant="link" className="mt-4 text-xs">
                  <Link to="/analysis" search={{ project: project.id }}>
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
