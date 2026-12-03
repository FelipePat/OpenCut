import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RightsPanel } from "./rights";

const rightsResponse = {
  summary: "1 sinal(is) de revisão; crédito automático: sim",
  report: {
    schema_version: "opencut-rights/1",
    project_id: "demo",
    checked_at: "2026-12-03T12:00:00+00:00",
    flags: [
      {
        candidate_id: "cut-1",
        reason: "Trecho com possível material de terceiros",
        severity: "review",
        evidence: "música",
      },
    ],
    auto_credit_applied: true,
    attribution: "Demo channel",
    license: "own",
    note: "Relatório heurístico para revisão humana.",
  },
  artifact: "C:/workspaces/demo/analysis/rights_report.json",
  artifact_url: "/api/projects/demo/files/analysis/rights_report.json",
};

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <RightsPanel projectId="demo" />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve(
        new Response(JSON.stringify(rightsResponse), {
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

describe("Rights panel", () => {
  it("only calls the engine after the user asks for a check", async () => {
    renderPanel();

    expect(fetch).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /check rights/i }));

    await waitFor(() => expect(screen.getByText(/need review/i)).toBeInTheDocument());
    expect(fetch).toHaveBeenCalledWith("/api/projects/demo/rights", undefined);
    expect(screen.getByText("own")).toBeInTheDocument();
    expect(screen.getByText("Demo channel")).toBeInTheDocument();
    expect(screen.getByText("Trecho com possível material de terceiros")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /open report json/i })).toHaveAttribute(
      "href",
      "/api/projects/demo/files/analysis/rights_report.json",
    );
  });
});
