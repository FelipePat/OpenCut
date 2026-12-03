import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { Search, LayoutGrid, List, ArrowUpRight, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "./store";
import { filterProjects } from "./model";
import { PageHeading, ProjectCard, EmptyProjects, Status } from "./shared";
import { ProjectImage } from "./project-image";
export function Projects({ initialQuery = "" }: { initialQuery?: string }) {
  const { projects, error, refresh } = useWorkspace();
  const [query, setQuery] = useState(initialQuery);
  const [status, setStatus] = useState("All statuses");
  const [sort, setSort] = useState("Newest first");
  const [view, setView] = useState("grid");
  const filtered = filterProjects(projects, query, status, sort);
  return (
    <>
      <PageHeading
        title="Projects"
        description={`${projects.length} projects. Endless possibilities.`}
      />
      {error && (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          <span>{error}</span>
          <Button variant="outline" size="sm" onClick={() => void refresh()}>
            <RefreshCw />
            Retry
          </Button>
        </div>
      )}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="flex h-10 min-w-48 items-center gap-2 rounded-md border border-border bg-card px-3">
          <Search size={15} className="text-muted-foreground" />
          <input
            aria-label="Search projects"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search projects..."
            className="bg-transparent text-xs outline-none"
          />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Filter by status"
            className="filter-select"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            {["All statuses", "Ready", "Analyzing", "Draft", "Failed"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
          <select
            aria-label="Sort projects"
            className="filter-select"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <option>Newest first</option>
            <option>Name</option>
          </select>
          <div className="flex rounded-md border border-border p-1">
            <Button
              variant={view === "grid" ? "secondary" : "ghost"}
              size="icon"
              className="size-7"
              aria-label="Grid view"
              title="Grid view"
              onClick={() => setView("grid")}
            >
              <LayoutGrid />
            </Button>
            <Button
              variant={view === "list" ? "secondary" : "ghost"}
              size="icon"
              className="size-7"
              aria-label="List view"
              title="List view"
              onClick={() => setView("list")}
            >
              <List />
            </Button>
          </div>
        </div>
      </div>
      {filtered.length ? (
        view === "grid" ? (
          <div className="project-grid">
            {filtered.map((p) => (
              <ProjectCard key={p.id} project={p} />
            ))}
          </div>
        ) : (
          <div className="table-container rounded-md border border-border">
            <table className="render-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Created</th>
                  <th>Duration</th>
                  <th>Cuts</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filtered.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <div className="flex items-center gap-3">
                        <ProjectImage
                          image={p.image}
                          name={p.name}
                          className="h-10 w-16 rounded object-cover"
                        />
                        {p.name}
                      </div>
                    </td>
                    <td>{p.created}</td>
                    <td>{p.duration}</td>
                    <td>{p.cuts}</td>
                    <td>
                      <Status status={p.status} />
                    </td>
                    <td>
                      <Button asChild variant="ghost" size="icon">
                        <Link to="/editor" search={{ project: p.id }} aria-label={`Open ${p.name}`}>
                          <ArrowUpRight />
                        </Link>
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : projects.length ? (
        <div className="empty-state">
          <Search className="mx-auto mb-4" />
          <h2 className="text-base text-foreground">No matching projects</h2>
          <p className="mt-2">Try a different search or filter.</p>
          <Button
            variant="ghost"
            className="mt-4"
            onClick={() => {
              setQuery("");
              setStatus("All statuses");
            }}
          >
            Clear filters
          </Button>
        </div>
      ) : (
        <EmptyProjects />
      )}
    </>
  );
}
