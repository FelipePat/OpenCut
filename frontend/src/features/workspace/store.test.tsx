import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WorkspaceProvider, useWorkspace } from "./store";

const summary = {
  project_id: "demo-project",
  title: "Demo project",
  status: "analyzed",
  created_at: "2026-12-01T10:00:00+00:00",
  updated_at: "2026-12-01T10:05:00+00:00",
  duration_s: 60,
  candidate_count: 2,
  approved_candidate_count: 1,
  render_count: 0,
  thumbnail_url: null,
  source: {
    input_type: "youtube_url",
    origin: "https://example.com/video",
    video_id: "demo",
    local_video_path: null,
    title: "Demo source",
    channel: null,
    duration_s: 60,
    width: null,
    height: null,
    fps: null,
  },
  settings: {
    default_format: "9:16",
    language: "auto",
    auto_crop_enabled: true,
    jump_cut_enabled: true,
  },
};

function Probe() {
  const { settings, updateSettings, ready, projects, error } = useWorkspace();
  return (
    <>
      <output data-testid="projects">{ready ? projects.length : "loading"}</output>
      <output data-testid="language">{settings.language}</output>
      <output data-testid="error">{error ?? ""}</output>
      <button onClick={() => updateSettings({ ...settings, language: "pt" })}>save</button>
    </>
  );
}

function renderWorkspace() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <WorkspaceProvider>
        <Probe />
      </WorkspaceProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify({ projects: [summary] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    ),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Workspace API state", () => {
  it("loads projects from the local API", async () => {
    renderWorkspace();
    await waitFor(() => expect(screen.getByTestId("projects")).toHaveTextContent("1"));
    expect(screen.getByTestId("error")).toHaveTextContent("");
  });

  it("persists local preferences after hydration", async () => {
    renderWorkspace();
    await waitFor(() => expect(screen.getByTestId("projects")).toHaveTextContent("1"));
    fireEvent.click(screen.getByRole("button", { name: "save" }));
    await waitFor(() =>
      expect(JSON.parse(localStorage.getItem("opencut-workspace-v2") ?? "{}")).toMatchObject({
        language: "pt",
      }),
    );
  });
});
