import { Link } from "@tanstack/react-router";
import { Check, Circle, LoaderCircle, Cpu, ArrowRight, FileVideo } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "./store";
import { analysisSteps } from "./model";
import { PageHeading } from "./shared";
import { ProjectImage } from "./project-image";
export function Analysis({ projectId }: { projectId?: string }) {
  const { projects } = useWorkspace();
  const project = projects.find((p) => p.id === projectId) ?? projects[0];
  const isDemo = project?.demo === true;
  const progress = isDemo ? 58 : 0;
  return (
    <>
      <PageHeading
        title="Video analysis"
        description={project?.name ?? "Prepare your video for analysis."}
        action={false}
      />
      {!project ? (
        <div className="empty-state">
          No project selected.
          <Button asChild className="mt-5">
            <Link to="/new-project">New Project</Link>
          </Button>
        </div>
      ) : (
        <div className="mx-auto max-w-3xl">
          <div className="mb-8 flex items-center gap-4 border-b border-border pb-6">
            <ProjectImage
              image={project.image}
              name={project.name}
              className="h-16 w-28 rounded-md object-cover"
            />
            <div>
              <h2 className="text-base font-medium">{project.name}</h2>
              <p className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
                <FileVideo size={13} />
                {project.source}
              </p>
            </div>
          </div>
          <div className="mb-8">
            <div className="mb-3 flex justify-between text-sm">
              <span>
                {isDemo
                  ? "Finding the best moments · demo preview"
                  : "Waiting for the Python engine"}
              </span>
              <span className="text-primary">{progress}%</span>
            </div>
            <div className="progress-track">
              <div className={`progress-fill ${isDemo ? "w-[58%]" : "w-0"}`} />
            </div>
            <div className="mt-3 flex justify-between text-xs text-muted-foreground">
              <span>{isDemo ? "Preview of the analysis workflow" : "Project saved locally"}</span>
              <span>Elapsed: {isDemo ? "01:42" : "00:00"}</span>
            </div>
          </div>
          <div className="space-y-1">
            {analysisSteps.map((step, i) => (
              <div key={step} className="flex items-center gap-4 border-b border-border py-4">
                <span
                  className={`grid size-8 place-items-center rounded-full ${isDemo && i < 4 ? "bg-success/10 text-success" : isDemo && i === 4 ? "bg-primary/15 text-primary" : "bg-secondary text-muted-foreground"}`}
                >
                  {isDemo && i < 4 ? (
                    <Check size={16} />
                  ) : isDemo && i === 4 ? (
                    <LoaderCircle size={16} />
                  ) : (
                    <Circle size={14} />
                  )}
                </span>
                <span className="flex-1 text-sm">{step}</span>
                <span className="text-xs text-muted-foreground">
                  {isDemo && i < 4 ? "Completed" : isDemo && i === 4 ? "Demo preview" : "Pending"}
                </span>
              </div>
            ))}
          </div>
          <div className="mt-7 flex items-start gap-3 rounded-md border border-warning/20 bg-warning/5 p-4">
            <Cpu size={18} className="mt-0.5 shrink-0 text-warning" />
            <div>
              <p className="text-sm font-medium">Local engine not connected</p>
              <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                Real transcription, AI analysis and rendering require the original OpenCut Python
                engine. No processing is running in this preview.
              </p>
              <Button asChild variant="link" className="mt-2 h-auto p-0 text-xs">
                <Link to="/settings">
                  Open engine settings
                  <ArrowRight />
                </Link>
              </Button>
            </div>
          </div>
          <div className="mt-6 flex justify-end">
            <Button asChild variant="outline">
              <Link to="/editor" search={{ project: project.id }}>
                Open editor
                <ArrowRight />
              </Link>
            </Button>
          </div>
        </div>
      )}
    </>
  );
}
