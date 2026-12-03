import { Link } from "@tanstack/react-router";
import {
  ArrowUpRight,
  Clock3,
  Scissors,
  MoreHorizontal,
  Trash2,
  FolderOpen,
  Plus,
} from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { toast } from "sonner";
import { type Project } from "./model";
import { useWorkspace } from "./store";
import { ProjectImage } from "./project-image";
export function Status({ status }: { status: string }) {
  return (
    <span className="status-pill" data-status={status}>
      <span className="size-1 rounded-full bg-current" />
      {status}
    </span>
  );
}
export function PageHeading({
  title,
  description,
  action = true,
}: {
  title: string;
  description: string;
  action?: boolean;
}) {
  return (
    <div className="page-heading mb-8 flex items-center justify-between">
      <div>
        <h1 className="text-[27px] font-semibold leading-tight">{title}</h1>
        <p className="mt-2 text-[13px] text-muted-foreground">{description}</p>
      </div>
      {action && (
        <Button asChild>
          <Link to="/new-project">
            <Plus />
            New Project
          </Link>
        </Button>
      )}
    </div>
  );
}
export function ProjectCard({ project }: { project: Project }) {
  const [confirm, setConfirm] = useState(false);
  const { deleteProject } = useWorkspace();
  return (
    <>
      <article className="project-card">
        <Link
          to="/editor"
          search={{ project: project.id }}
          className="block thumbnail"
          aria-label={`Open ${project.name}`}
        >
          <ProjectImage image={project.image} name={project.name} />
          <span className="thumbnail-time">{project.duration}</span>
        </Link>
        <div className="p-4">
          <div className="flex items-center justify-between gap-2">
            <Link
              to="/editor"
              search={{ project: project.id }}
              className="min-w-0 truncate text-[13px] font-medium"
            >
              {project.name}
            </Link>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-6 shrink-0"
                  aria-label={`Options for ${project.name}`}
                >
                  <MoreHorizontal />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem asChild>
                  <Link to="/editor" search={{ project: project.id }}>
                    <FolderOpen />
                    Open project
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => setConfirm(true)} className="text-destructive">
                  <Trash2 />
                  Delete project
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
          <div className="mt-2.5 flex gap-3 text-[11px] text-muted-foreground">
            <span className="flex items-center gap-1">
              <Clock3 size={11} />
              {project.created.slice(5).replace("-", "/")}
            </span>
            <span className="flex items-center gap-1">
              <Scissors size={11} />
              {project.cuts} cuts
            </span>
          </div>
          <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
            <Status status={project.status} />
            <Link
              to="/editor"
              search={{ project: project.id }}
              className="flex items-center gap-1 text-[11px] text-muted-foreground"
            >
              Open project
              <ArrowUpRight size={13} />
            </Link>
          </div>
        </div>
      </article>
      <Dialog open={confirm} onOpenChange={setConfirm}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete project?</DialogTitle>
            <DialogDescription>
              “{project.name}” will be removed from this workspace. Your original video will not be
              deleted.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirm(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={async () => {
                try {
                  await deleteProject(project.id);
                  toast.success("Project deleted");
                  setConfirm(false);
                } catch (error) {
                  toast.error(error instanceof Error ? error.message : "Could not delete project.");
                }
              }}
            >
              Delete project
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
export function EmptyProjects() {
  return (
    <div className="empty-state">
      <FolderOpen className="mx-auto mb-4" size={32} />
      <h2 className="text-lg font-medium text-foreground">No projects yet</h2>
      <p className="mb-5 mt-2 text-sm">Your next story starts here.</p>
      <Button asChild>
        <Link to="/new-project">
          <Plus />
          New Project
        </Link>
      </Button>
    </div>
  );
}
