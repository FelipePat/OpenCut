import { createFileRoute } from "@tanstack/react-router";
import { Editor } from "@/features/workspace/editor";
import { pageHead } from "@/features/workspace/meta";
export const Route = createFileRoute("/editor")({
  validateSearch: (s: Record<string, unknown>): { project?: string } =>
    typeof s["project"] === "string" ? { project: s["project"] } : {},
  head: () =>
    pageHead("Video editor", "Preview projects and prepare video clips in OpenCut Desktop."),
  component: EditorPage,
});
function EditorPage() {
  const { project } = Route.useSearch();
  return <Editor {...(project ? { projectId: project } : {})} />;
}
