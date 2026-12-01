import { createFileRoute } from "@tanstack/react-router";
import { Projects } from "@/features/workspace/projects";
import { pageHead } from "@/features/workspace/meta";
export const Route = createFileRoute("/projects")({
  validateSearch: (search: Record<string, unknown>): { q?: string } =>
    typeof search["q"] === "string" ? { q: search["q"] } : {},
  head: () => pageHead("Projects", "Organize and manage your local OpenCut video projects."),
  component: ProjectsPage,
});
function ProjectsPage() {
  const { q } = Route.useSearch();
  return <Projects initialQuery={q ?? ""} />;
}
