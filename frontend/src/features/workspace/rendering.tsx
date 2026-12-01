import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { Download, Film, CircleCheck, HardDrive, ArrowUpRight, FolderOpen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { useWorkspace } from "./store";
import { PageHeading, Status } from "./shared";
import { ProjectImage } from "./project-image";
export function Rendering({ projectId }: { projectId?: string }) {
  const { projects, settings } = useWorkspace();
  const [selected, setSelected] = useState(projectId ?? projects[0]?.id ?? "");
  const [format, setFormat] = useState("MP4 · H.264");
  const [resolution, setResolution] = useState("1080p");
  const project = projects.find((p) => p.id === selected);
  return (
    <>
      <PageHeading
        title="Rendering"
        description="The final step between a great moment and a great video."
        action={false}
      />
      <div className="form-grid grid grid-cols-[minmax(0,1fr)_300px] gap-8">
        <div>
          <div className="section-heading">
            <h2>Processing history</h2>
            <span className="text-xs text-muted-foreground">Demo projects</span>
          </div>
          <div className="table-container rounded-md border border-border">
            <table className="render-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Clips</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {projects.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <div className="flex items-center gap-3">
                        <ProjectImage
                          image={p.image}
                          name={p.name}
                          className="h-10 w-16 rounded object-cover"
                        />
                        <span>{p.name}</span>
                      </div>
                    </td>
                    <td>{p.cuts}</td>
                    <td>
                      <Status status={p.status} />
                    </td>
                    <td>
                      <Button asChild variant="ghost" size="icon">
                        <Link to="/editor" search={{ project: p.id }} aria-label={`Edit ${p.name}`}>
                          <ArrowUpRight />
                        </Link>
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!projects.length && (
              <p className="p-10 text-center text-muted-foreground">No render jobs yet.</p>
            )}
          </div>
          <div className="mt-8 border-t border-border pt-6">
            <h2 className="mb-4 text-sm font-medium">Render queue</h2>
            <div className="empty-state border border-dashed border-border">
              <Film className="mx-auto mb-4" size={28} />
              <p className="text-sm text-foreground">Your queue is clear</p>
              <p className="mt-2 text-xs">Connect the local engine to render your clips.</p>
            </div>
          </div>
        </div>
        <aside className="border-l border-border pl-7 max-[760px]:border-0 max-[760px]:pl-0">
          <h2 className="mb-6 text-base font-medium">Export settings</h2>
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
            <select id="format" value={format} onChange={(e) => setFormat(e.target.value)}>
              <option>MP4 · H.264</option>
              <option>MP4 · H.265</option>
              <option>WebM · VP9</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="resolution">Resolution</label>
            <select
              id="resolution"
              value={resolution}
              onChange={(e) => setResolution(e.target.value)}
            >
              <option>1080p</option>
              <option>720p</option>
              <option>2160p</option>
            </select>
          </div>
          <div className="mb-6 border-t border-border pt-5">
            <p className="mb-2 text-xs text-muted-foreground">Output folder</p>
            <p className="break-all text-xs leading-relaxed">
              {project?.options?.outputDirectory ?? settings.outputDirectory}
            </p>
            <Button asChild variant="link" className="mt-3 h-auto p-0 text-xs">
              <Link to="/settings">
                <FolderOpen />
                Change folder
              </Link>
            </Button>
          </div>
          <Button
            className="w-full"
            disabled={!project?.cuts}
            onClick={() =>
              toast.warning(
                "Export settings are ready. Connect the Python engine to render real videos.",
              )
            }
          >
            <Download />
            Export {project?.cuts ?? 0} clips
          </Button>
          <p className="mt-4 flex items-center gap-2 text-[10px] text-muted-foreground">
            <HardDrive size={12} />
            Rendered locally. Never uploaded.
          </p>
        </aside>
      </div>
    </>
  );
}
