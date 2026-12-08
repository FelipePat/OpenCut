// @vitest-environment node
import { describe, expect, it } from "vitest";

import type { ApiSubtitleCue } from "./api";
import { buildSubtitleOverrides } from "./subtitle-editor";

function cue(patch: Partial<ApiSubtitleCue> = {}): ApiSubtitleCue {
  return {
    index: 0,
    source_start: 10,
    start: 0,
    end: 1,
    text: "original",
    override: null,
    edited_text: "original",
    ...patch,
  };
}

describe("buildSubtitleOverrides", () => {
  it("keeps only changed, non-empty lines", () => {
    const cues = [cue(), cue({ index: 1, source_start: 11, text: "dois" })];

    expect(buildSubtitleOverrides(cues, { "10": " corrigido ", "11": "dois" })).toEqual([
      { source_start: 10, text: "corrigido" },
    ]);
  });

  it("returns an empty list when everything matches the original", () => {
    expect(buildSubtitleOverrides([cue()], { "10": "original" })).toEqual([]);
  });
});
