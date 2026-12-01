import { createFileRoute } from "@tanstack/react-router";
import { Dashboard } from "@/features/workspace/dashboard";
import { pageHead } from "@/features/workspace/meta";

// The home route ships no og:image, so serve-time hosting can inject the
// project's social preview (explicit og:image or latest screenshot).
export const Route = createFileRoute("/")({
  head: () =>
    pageHead(
      "Dashboard",
      "Your private, local video editing and automation workspace. OpenCut Desktop.",
    ),
  component: Dashboard,
});
