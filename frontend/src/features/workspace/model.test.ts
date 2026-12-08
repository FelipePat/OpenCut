// @vitest-environment node
import { describe, expect, it } from "vitest";
import {
  analysisSteps,
  filterProjects,
  formatDuration,
  statusLabel,
  validateSource,
  type Project,
} from "./model";

const projects: Project[] = [
  {
    id: "city",
    name: "Tokyo after hours",
    image: "",
    source: "tokyo_nightwalk.mp4",
    created: "2026-11-30",
    duration: "08:16",
    cuts: 6,
    status: "Analyzing",
  },
  {
    id: "coast",
    name: "A quieter kind of adventure",
    image: "",
    source: "coast_journey.mp4",
    created: "2026-11-29",
    duration: "16:04",
    cuts: 9,
    status: "Ready",
  },
];

describe("Local video project rules", () => {
  it("supports a local video without any upload", () => {
    expect(validateSource("C:\\Videos\\source.mp4", false)).toBeNull();
    expect(validateSource("source.txt", false)).not.toBeNull();
  });
  it("validates a video URL", () => {
    expect(validateSource("https://example.com/video", true)).toBeNull();
    expect(validateSource("file:///private/video", true)).not.toBeNull();
  });
  it("filters project names and statuses together", () => {
    expect(filterProjects(projects, "Tokyo", "Analyzing", "Newest first").map((p) => p.id)).toEqual([
      "city",
    ]);
    expect(filterProjects(projects, "Tokyo", "Ready", "Newest first")).toEqual([]);
  });
  it("sorts projects by name", () => {
    expect(filterProjects(projects, "", "All statuses", "Name")[0]?.id).toBe("coast");
  });
  it("tracks the five stages of the real pipeline", () => {
    expect(analysisSteps).toEqual([
      "Importing video",
      "Transcribing audio",
      "AI analysis",
      "Review & edit",
      "Ready to render",
    ]);
  });
  it("maps engine statuses to workspace labels", () => {
    expect(statusLabel("created")).toBe("Draft");
    expect(statusLabel("transcribed")).toBe("Analyzing");
    expect(statusLabel("analyzed")).toBe("Ready");
    expect(statusLabel("failed")).toBe("Failed");
  });
  it("formats durations and handles missing values", () => {
    expect(formatDuration(65)).toBe("1:05");
    expect(formatDuration(3661)).toBe("1:01:01");
    expect(formatDuration(null)).toBe("—");
  });
});
