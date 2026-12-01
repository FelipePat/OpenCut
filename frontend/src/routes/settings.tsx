import { createFileRoute } from "@tanstack/react-router";
import { Settings } from "@/features/workspace/settings";
import { pageHead } from "@/features/workspace/meta";
export const Route = createFileRoute("/settings")({
  head: () =>
    pageHead(
      "Settings",
      "Manage local output folders, analysis preferences and engine integration.",
    ),
  component: Settings,
});
