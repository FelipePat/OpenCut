import { createFileRoute } from "@tanstack/react-router";
import { Rendering } from "@/features/workspace/rendering";
import { pageHead } from "@/features/workspace/meta";
export const Route = createFileRoute("/rendering")({
  validateSearch: (s: Record<string, unknown>): { project?: string } =>
    typeof s["project"] === "string" ? { project: s["project"] } : {},
  head: () => pageHead("Rendering", "Prepare local video exports and view processing history."),
  component: RenderingPage,
});
function RenderingPage() {
  const { project } = Route.useSearch();
  return <Rendering {...(project ? { projectId: project } : {})} />;
}
