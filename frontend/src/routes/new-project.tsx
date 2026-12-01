import { createFileRoute } from "@tanstack/react-router";
import { NewProject } from "@/features/workspace/new-project";
import { pageHead } from "@/features/workspace/meta";
export const Route = createFileRoute("/new-project")({
  head: () => pageHead("New project", "Create a local video project with OpenCut Desktop."),
  component: NewProject,
});
