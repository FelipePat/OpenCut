import { useState } from "react";
import {
  CircleAlert,
  FileJson,
  LoaderCircle,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { useRightsReport } from "./queries";

function severityClass(severity: string): string {
  return severity === "review" ? "text-destructive" : "text-muted-foreground";
}

/**
 * Rights checks are heuristic signals for human review. They do not detect
 * Content ID matches and are not a legal clearance.
 */
export function RightsPanel({ projectId }: { projectId?: string }) {
  const [requested, setRequested] = useState(false);
  const rights = useRightsReport(projectId, requested);
  const data = rights.data;
  const report = data?.report;
  const error = rights.error instanceof Error ? rights.error.message : null;
  const reviewFlags = report?.flags.filter((flag) => flag.severity === "review").length ?? 0;

  function check() {
    if (!requested) {
      setRequested(true);
      return;
    }
    void rights.refetch();
  }

  return (
    <section className="mt-8 border-t border-border pt-6">
      <div className="section-heading">
        <h2 className="flex items-center gap-2">
          <ShieldCheck size={16} className="text-primary" />
          Rights &amp; provenance
        </h2>
        <Button
          variant="outline"
          size="sm"
          onClick={check}
          disabled={!projectId || rights.isFetching}
        >
          {rights.isFetching ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
          {requested ? "Refresh check" : "Check rights"}
        </Button>
      </div>
      <p className="mb-4 text-xs leading-relaxed text-muted-foreground">
        Heuristic signals for human review. This is not a Content ID scan or a guarantee of
        monetization.
      </p>

      {!requested && (
        <div className="rounded-md border border-dashed border-border px-4 py-6 text-center text-xs text-muted-foreground">
          Run a local check to review licensing, attribution and possible third-party excerpts.
        </div>
      )}

      {requested && rights.isLoading && (
        <div className="flex items-center gap-2 rounded-md border border-border bg-card px-4 py-5 text-xs text-muted-foreground">
          <LoaderCircle size={15} className="animate-spin text-primary" />
          Checking licensing and transcript signals...
        </div>
      )}

      {error && (
        <p className="flex items-start gap-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
          <CircleAlert size={14} className="mt-0.5 shrink-0" />
          {error}
        </p>
      )}

      {data && report && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-card px-4 py-3">
            <div>
              <p className="text-sm font-medium">
                {reviewFlags ? `${reviewFlags} item(s) need review` : "No review flags found"}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">{data.summary}</p>
            </div>
            <span
              className={`flex items-center gap-2 text-xs ${
                reviewFlags ? "text-destructive" : "text-success"
              }`}
            >
              {reviewFlags ? <ShieldAlert size={15} /> : <ShieldCheck size={15} />}
              {reviewFlags ? "Review" : "Clear"}
            </span>
          </div>

          <div className="grid gap-2 text-xs sm:grid-cols-2">
            <div className="rounded-md border border-border px-3 py-2.5">
              <span className="block text-[10px] uppercase tracking-wide text-muted-foreground">
                Source license
              </span>
              <span className="mt-1 block">{report.license || "Not informed"}</span>
            </div>
            <div className="rounded-md border border-border px-3 py-2.5">
              <span className="block text-[10px] uppercase tracking-wide text-muted-foreground">
                Attribution
              </span>
              <span className="mt-1 block">{report.attribution || "Not informed"}</span>
            </div>
            <div className="rounded-md border border-border px-3 py-2.5">
              <span className="block text-[10px] uppercase tracking-wide text-muted-foreground">
                Auto credit
              </span>
              <span className="mt-1 block">
                {report.auto_credit_applied ? "Applied" : "Disabled"}
              </span>
            </div>
            <div className="rounded-md border border-border px-3 py-2.5">
              <span className="block text-[10px] uppercase tracking-wide text-muted-foreground">
                Checked at
              </span>
              <span className="mt-1 block">
                {new Date(report.checked_at).toLocaleString()}
              </span>
            </div>
          </div>

          {report.flags.length ? (
            <div className="divide-y divide-border rounded-md border border-border">
              {report.flags.map((flag, index) => (
                <div key={`${flag.candidate_id}-${index}`} className="px-3 py-2.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">{flag.reason}</span>
                    <span className={`text-[10px] uppercase tracking-wide ${severityClass(flag.severity)}`}>
                      {flag.severity}
                    </span>
                  </div>
                  <p className="mt-1 text-[10px] text-muted-foreground">
                    {flag.candidate_id === "project"
                      ? "Project settings"
                      : `Cut ${flag.candidate_id}`}
                    {flag.evidence ? ` · ${flag.evidence}` : ""}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <p className="rounded-md border border-success/20 bg-success/5 px-3 py-2 text-xs text-muted-foreground">
              No heuristic flags were found for the current approved cuts.
            </p>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="max-w-xl text-[10px] leading-relaxed text-muted-foreground">
              {report.note}
            </p>
            {data.artifact_url && (
              <Button asChild variant="link" className="h-auto p-0 text-xs">
                <a href={data.artifact_url} target="_blank" rel="noreferrer">
                  <FileJson />
                  Open report JSON
                </a>
              </Button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
