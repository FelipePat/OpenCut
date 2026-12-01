import { createFileRoute } from "@tanstack/react-router";
import { Analysis } from "@/features/workspace/analysis";
import { pageHead } from "@/features/workspace/meta";
export const Route = createFileRoute("/analysis")({
  validateSearch: (s: Record<string, unknown>): { project?: string } =>
    typeof s["project"] === "string" ? { project: s["project"] } : {},
  head: () =>
    pageHead("Video analysis", "Follow local video transcription, cut discovery and processing."),
  component: AnalysisPage,
});
function AnalysisPage() {
  const { project } = Route.useSearch();
  return <Analysis {...(project ? { projectId: project } : {})} />;
}
