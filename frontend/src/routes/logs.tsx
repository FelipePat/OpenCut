import { createFileRoute } from "@tanstack/react-router";
import { Logs } from "@/features/workspace/logs";
import { pageHead } from "@/features/workspace/meta";

export const Route = createFileRoute("/logs")({
  head: () => pageHead("Logs", "Analyze persistent job logs and errors."),
  component: Logs,
});
