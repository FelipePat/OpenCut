import { describe, expect, it } from "vitest";
import { analysisSteps, demoProjects, filterProjects, validateSource } from "./model";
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
    expect(
      filterProjects(demoProjects, "Tokyo", "Analyzing", "Newest first").map((p) => p.id),
    ).toEqual(["city"]);
    expect(filterProjects(demoProjects, "Tokyo", "Ready", "Newest first")).toEqual([]);
  });
  it("sorts projects by name", () => {
    expect(filterProjects(demoProjects, "", "All statuses", "Name")[0]?.id).toBe("coast");
  });
  it("keeps the seven original engine processing stages", () => {
    expect(analysisSteps).toEqual([
      "Importing video",
      "Extracting audio",
      "Transcribing",
      "AI analysis",
      "Finding cuts",
      "Auto-crop",
      "Preparing for rendering",
    ]);
  });
});
