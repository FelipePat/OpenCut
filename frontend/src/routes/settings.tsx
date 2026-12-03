import { createFileRoute } from "@tanstack/react-router";
import { Settings } from "@/features/workspace/settings";
import { pageHead } from "@/features/workspace/meta";
export const Route = createFileRoute("/settings")({
  head: () =>
    pageHead(
      "Settings",
      "Manage local analysis preferences and the Python engine connection.",
    ),
  component: Settings,
});
