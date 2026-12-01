import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { WorkspaceProvider, useWorkspace } from "./store";
function Probe() {
  const { settings, updateSettings, ready } = useWorkspace();
  return (
    <>
      <output data-testid="directory">{ready ? settings.outputDirectory : "loading"}</output>
      <button
        onClick={() =>
          updateSettings({ ...settings, outputDirectory: "C:\\Videos\\OpenCut output" })
        }
      >
        save
      </button>
    </>
  );
}
beforeEach(() => localStorage.clear());
afterEach(cleanup);
describe("Standalone workspace persistence", () => {
  it("restores the saved output directory after a new mount", async () => {
    const view = render(
      <WorkspaceProvider>
        <Probe />
      </WorkspaceProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "save" }));
    await waitFor(() =>
      expect(
        JSON.parse(localStorage.getItem("opencut-workspace-v1") ?? "{}").settings.outputDirectory,
      ).toBe("C:\\Videos\\OpenCut output"),
    );
    view.unmount();
    render(
      <WorkspaceProvider>
        <Probe />
      </WorkspaceProvider>,
    );
    await waitFor(() =>
      expect(screen.getByTestId("directory")).toHaveTextContent("C:\\Videos\\OpenCut output"),
    );
  });
});
